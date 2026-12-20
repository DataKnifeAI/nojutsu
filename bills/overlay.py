"""Match Deckprism transactions to bill identities and write an overlay."""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from calendar import monthrange
from datetime import date, datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

RETURN_MARKERS = (
    "return web authorized",
    "return payment",
    "payment reversal",
)


def _haystack(txn: dict) -> str:
    return f"{txn.get('description') or ''} {txn.get('payee') or ''}".lower()


def _amount(txn: dict) -> float:
    try:
        return float(txn.get("amount") or 0)
    except (TypeError, ValueError):
        return 0.0


def _posted_date(txn: dict) -> date | None:
    raw = txn.get("posted")
    if raw is None:
        return None
    try:
        return datetime.fromtimestamp(int(raw), tz=timezone.utc).date()
    except (TypeError, ValueError, OSError):
        return None


def match_txn(identity: dict, txn: dict) -> bool:
    hay = _haystack(txn)
    if any(marker in hay for marker in RETURN_MARKERS):
        return False
    needles = [str(n).lower() for n in identity.get("match") or [] if n]
    return any(needle in hay for needle in needles)


def due_date(identity: dict, today: date) -> date:
    day = int(identity.get("dueDay") or 1)
    if (identity.get("cadence") or "monthly") == "yearly":
        month = int(identity.get("dueMonth") or 1)
        last = monthrange(today.year, month)[1]
        return date(today.year, month, min(max(day, 1), last))
    last = monthrange(today.year, today.month)[1]
    return date(today.year, today.month, min(max(day, 1), last))


def in_cycle(identity: dict, posted: date, today: date) -> bool:
    if (identity.get("cadence") or "monthly") == "yearly":
        return posted.year == today.year
    return posted.year == today.year and posted.month == today.month


def row_status(identity: dict, last_paid: date | None, today: date) -> str:
    due = due_date(identity, today)
    if last_paid is not None and in_cycle(identity, last_paid, today):
        return "paid"
    if today > due:
        return "overdue"
    if (due - today).days > 14:
        return "scheduled"
    return "due"


def _debits(identity: dict, accounts: list) -> list[tuple[date, float, bool]]:
    hits: list[tuple[date, float, bool]] = []
    for account in accounts:
        for txn in account.get("transactions") or []:
            if not match_txn(identity, txn):
                continue
            if _amount(txn) >= 0:
                continue
            posted = _posted_date(txn)
            if posted is None:
                continue
            hits.append((posted, abs(_amount(txn)), bool(txn.get("pending"))))
    hits.sort(key=lambda item: (item[0], item[2], item[1]))
    return hits


def build_overlay(identities: list, payload: dict, today: date | None = None) -> dict:
    today = today or date.today()
    accounts = payload.get("accounts") or []
    items = []
    for ident in identities:
        hits = _debits(ident, accounts)
        posted_hits = [hit for hit in hits if not hit[2]]
        pending_hits = [hit for hit in hits if hit[2]]
        last_posted = posted_hits[-1] if posted_hits else None
        last_pending = pending_hits[-1] if pending_hits else None
        last_paid = last_posted[0] if last_posted else None
        pending = False
        amount = None
        if last_pending and (last_posted is None or last_pending[0] >= last_posted[0]):
            amount = f"{last_pending[1]:.2f}"
            pending = True
        elif last_posted:
            amount = f"{last_posted[1]:.2f}"
        status = row_status(ident, last_paid, today)
        due = due_date(ident, today)
        items.append(
            {
                "id": ident.get("id"),
                "status": status,
                "amount": amount,
                "pending": pending,
                "lastPaid": last_paid.isoformat() if last_paid else None,
                "due": due.isoformat(),
            }
        )
    return {
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "items": items,
    }


def load_identities(path: Path) -> list:
    doc = json.loads(path.read_text())
    return list(doc.get("items") or [])


def txn_window(now: int | None = None) -> tuple[str, str]:
    end = now if now is not None else int(time.time())
    start = end - 90 * 86400
    return str(start), str(end)


def parse_tool_result(rpc: dict) -> dict:
    if rpc.get("error"):
        raise RuntimeError("deckprism mcp error")
    result = rpc.get("result") or {}
    if result.get("isError"):
        raise RuntimeError("deckprism tool error")
    for item in result.get("content") or []:
        if isinstance(item, dict) and item.get("type") == "text":
            parsed = json.loads(item.get("text") or "{}")
            if isinstance(parsed, dict):
                if parsed.get("error"):
                    raise RuntimeError("deckprism tool error")
                return parsed
            raise RuntimeError("deckprism tool result is not an object")
    raise RuntimeError("deckprism empty result")


def _read_rpc(response) -> dict:
    raw = response.read().decode()
    if not raw.strip():
        return {}
    ctype = response.headers.get("Content-Type") or ""
    if "text/event-stream" in ctype or raw.startswith(("event:", "data:")):
        parsed: list[dict] = []
        for line in raw.splitlines():
            if not line.startswith("data:"):
                continue
            chunk = line[5:].strip()
            if not chunk or chunk == "[DONE]":
                continue
            item = json.loads(chunk)
            if isinstance(item, dict):
                parsed.append(item)
        for item in reversed(parsed):
            if "result" in item or "error" in item:
                return item
        return parsed[-1] if parsed else {}
    return json.loads(raw)


def _session_id(headers) -> str:
    if headers is None:
        return ""
    return headers.get("Mcp-Session-Id") or headers.get("mcp-session-id") or ""


def _mcp_post(
    url: str,
    token: str,
    payload: dict,
    *,
    expect_body: bool,
    session_id: str = "",
) -> tuple[dict, str]:
    body = json.dumps(payload).encode()
    request = Request(url, data=body, method="POST")
    request.add_header("Authorization", f"Bearer {token}")
    request.add_header("Accept", "application/json, text/event-stream")
    request.add_header("Content-Type", "application/json")
    if session_id:
        request.add_header("Mcp-Session-Id", session_id)
    try:
        with urlopen(request, timeout=60) as response:
            sid = _session_id(response.headers) or session_id
            return (_read_rpc(response) if expect_body else {}), sid
    except HTTPError as exc:
        code = exc.code
        sid = _session_id(exc.headers) or session_id
        try:
            exc.read()
        finally:
            exc.close()
        if expect_body is False and code == 202:
            return {}, sid
        raise RuntimeError(f"deckprism mcp fetch failed: {code}") from None
    except (URLError, TimeoutError, json.JSONDecodeError, OSError, ValueError):
        raise RuntimeError("deckprism mcp fetch failed") from None


def mcp_call(url: str, token: str, name: str, arguments: dict) -> dict:
    if not url or not token:
        raise RuntimeError("deckprism mcp fetch failed")
    init, session = _mcp_post(
        url,
        token,
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "nojutsu-bills", "version": "0"},
            },
        },
        expect_body=True,
    )
    if init.get("error"):
        raise RuntimeError("deckprism mcp error")
    _mcp_post(
        url,
        token,
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        expect_body=False,
        session_id=session,
    )
    rpc, _ = _mcp_post(
        url,
        token,
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        },
        expect_body=True,
        session_id=session,
    )
    return parse_tool_result(rpc)


def write_overlay(path: Path, overlay: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(overlay, indent=2) + "\n")
    tmp.replace(path)


def sync_once(
    identities_path: Path,
    out_path: Path,
    *,
    mcp_url: str = "",
    mcp_token: str = "",
    now: int | None = None,
) -> dict:
    identities = load_identities(identities_path) if identities_path.is_file() else []
    if not mcp_url or not mcp_token:
        overlay = _identities_only(identities)
        write_overlay(out_path, overlay)
        return overlay
    try:
        start, end = txn_window(now=now)
        payload = mcp_call(mcp_url, mcp_token, "get_transactions", {"start": start, "end": end})
    except RuntimeError as exc:
        print(f"overlay sync failed: {exc}", flush=True)
        kept = _read_overlay(out_path)
        if kept is not None:
            return kept
        overlay = _identities_only(identities)
        write_overlay(out_path, overlay)
        return overlay
    overlay = build_overlay(identities, payload)
    overlay["source"] = "deckprism"
    write_overlay(out_path, overlay)
    return overlay


def _read_overlay(path: Path) -> dict | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        return None
    return data


def _identities_only(identities: list) -> dict:
    overlay = build_overlay(identities, {"accounts": []})
    overlay["source"] = "identities-only"
    for item in overlay["items"]:
        item["status"] = "scheduled"
        item["amount"] = None
        item["lastPaid"] = None
        item["pending"] = False
    return overlay


def _handler(overlay_path: Path):
    class OverlayHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: object) -> None:
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

        def do_GET(self) -> None:  # noqa: N802
            if self.path in ("/healthz", "/overlay/healthz"):
                body = b"ok"
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if self.path not in ("/overlay/bills.json", "/bills-overlay.json"):
                self.send_error(404)
                return
            if not overlay_path.is_file():
                self.send_error(404)
                return
            body = overlay_path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return OverlayHandler


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write Nojutsu bills overlay from Deckprism")
    parser.add_argument("--identities", default="/usr/share/nginx/html/bills.json")
    parser.add_argument(
        "--mcp-url",
        default=os.environ.get(
            "DECKPRISM_MCP_URL",
            "http://deckprism.deckprism.svc.cluster.local/mcp",
        ),
    )
    parser.add_argument("--mcp-token", default=os.environ.get("DECKPRISM_MCP_TOKEN", ""))
    parser.add_argument("--out", default="/tmp/overlay/bills.json")
    parser.add_argument("--interval", type=int, default=0)
    parser.add_argument("--serve", type=int, default=0)
    args = parser.parse_args(argv)

    identities_path = Path(args.identities)
    out_path = Path(args.out)

    def tick() -> None:
        try:
            overlay = sync_once(
                identities_path,
                out_path,
                mcp_url=args.mcp_url,
                mcp_token=args.mcp_token,
            )
            print(f"overlay items={len(overlay.get('items') or [])}", flush=True)
        except Exception as exc:  # noqa: BLE001 — loop must survive a bad poll
            print(f"overlay sync failed: {type(exc).__name__}", flush=True)

    tick()
    if args.serve:
        server = ThreadingHTTPServer(("0.0.0.0", args.serve), _handler(out_path))

        def loop() -> None:
            while True:
                time.sleep(max(args.interval, 60))
                tick()

        if args.interval > 0:
            threading.Thread(target=loop, daemon=True).start()
        print(f"bills overlay on :{args.serve}", flush=True)
        server.serve_forever()
        return 0
    if args.interval > 0:
        while True:
            time.sleep(max(args.interval, 60))
            tick()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
