"""House/ranch bill identities and Deckprism overlay matching."""

from __future__ import annotations

import json
import re
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

from bills.overlay import (
    build_overlay,
    mcp_call,
    match_txn,
    parse_tool_result,
    row_status,
    txn_window,
)

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
DOLLAR = re.compile(r"\$\d|\d+\.\d{2}")
FIXTURE = "fixture"


def _txn(
    description: str,
    amount: str,
    ymd: str,
    payee: str = "",
    pending: bool = False,
) -> dict:
    posted = datetime.strptime(ymd, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    return {
        "id": f"{ymd}-{description[:12]}",
        "posted": int(posted.timestamp()),
        "amount": amount,
        "description": description,
        "payee": payee,
        "memo": "",
        "pending": pending,
        "transacted_at": int(posted.timestamp()),
        "mcc": None,
    }


def _identity(**overrides: object) -> dict:
    base = {
        "id": "smud",
        "name": "SMUD",
        "place": "house",
        "cadence": "monthly",
        "dueDay": 7,
        "match": ["smud", "sacramento municipal"],
        "owners": ["household"],
    }
    base.update(overrides)
    return base


class BillsIdentityTests(unittest.TestCase):
    def test_bills_json_has_no_dollar_amounts(self) -> None:
        raw = (SITE / "bills.json").read_text()
        self.assertIsNone(DOLLAR.search(raw))
        doc = json.loads(raw)
        self.assertTrue(doc["items"])
        places = set()
        for item in doc["items"]:
            self.assertTrue(item["id"])
            self.assertTrue(item["name"])
            self.assertIn(item["place"], ("house", "ranch"))
            self.assertIn(item["cadence"], ("monthly", "yearly"))
            self.assertIsInstance(item["dueDay"], int)
            self.assertTrue(item["match"])
            self.assertNotIn("amount", item)
            self.assertNotIn("lastPaid", item)
            places.add(item["place"])
        self.assertEqual(places, {"house", "ranch"})
        ids = [item["id"] for item in doc["items"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_catalog_has_bills_path(self) -> None:
        catalog = json.loads((SITE / "catalog.json").read_text())
        path_ids = [path["id"] for path in catalog["paths"]]
        section_ids = [section["id"] for section in catalog["sections"]]
        self.assertIn("bills", path_ids)
        self.assertIn("bills", section_ids)

    def test_bill_owners_exist(self) -> None:
        members = {m["id"] for m in json.loads((SITE / "members.json").read_text())["members"]}
        doc = json.loads((SITE / "bills.json").read_text())
        for item in doc["items"]:
            for owner in item.get("owners") or []:
                self.assertIn(owner, members)


class MatchTests(unittest.TestCase):
    def test_match_ignores_returned_ach(self) -> None:
        ident = _identity()
        debit = _txn("Web Authorized Pmt Smud", "-120.00", "2026-12-07", payee="Smud")
        bounced = _txn(
            "Return Web Authorized Payment Smud",
            "120.00",
            "2026-12-08",
            payee="Return Payment Smud",
        )
        self.assertTrue(match_txn(ident, debit))
        self.assertFalse(match_txn(ident, bounced))

    def test_match_privacycom_payee(self) -> None:
        ident = _identity(
            id="fidium",
            name="Fidium",
            match=["fidium"],
        )
        txn = _txn(
            "PwP FIDIUM LEGAC Privacycom~ Future Amount: 127.71 ~ Tran: ACHDW",
            "-127.71",
            "2026-12-09",
            payee="Fidium Legac Future Amount Tran Achdw",
        )
        self.assertTrue(match_txn(ident, txn))

    def test_identity_needles_match_memo_and_ignore_unrelated(self) -> None:
        ident = _identity(
            id="util",
            name="Utilities",
            match=["county epayment", "govhub"],
        )
        self.assertTrue(
            match_txn(
                ident,
                _txn(
                    "ACH COUNTY EPAYMENT",
                    "-85.00",
                    "2026-11-14",
                    payee="County Epayment",
                ),
            )
        )
        self.assertFalse(
            match_txn(
                ident,
                _txn("City newsletter", "-1.00", "2026-12-17", payee="Other City"),
            )
        )


class StatusTests(unittest.TestCase):
    def test_paid_when_matching_debit_this_cycle(self) -> None:
        ident = _identity()
        overlay = build_overlay(
            [ident],
            {"accounts": [{"transactions": [_txn("Web Authorized Pmt Smud", "-186.40", "2026-12-04", payee="Smud")]}]},
            today=date(2026, 12, 20),
        )
        row = overlay["items"][0]
        self.assertEqual(row["status"], "paid")
        self.assertEqual(row["amount"], "186.40")
        self.assertEqual(row["lastPaid"], "2026-12-04")

    def test_newer_pending_does_not_mask_posted_payment(self) -> None:
        ident = _identity()
        overlay = build_overlay(
            [ident],
            {
                "accounts": [
                    {
                        "transactions": [
                            _txn("Web Authorized Pmt Smud", "-186.40", "2026-12-04", payee="Smud"),
                            _txn(
                                "Web Authorized Pmt Smud",
                                "-190.00",
                                "2026-12-19",
                                payee="Smud",
                                pending=True,
                            ),
                        ]
                    }
                ]
            },
            today=date(2026, 12, 20),
        )
        row = overlay["items"][0]
        self.assertEqual(row["status"], "paid")
        self.assertEqual(row["lastPaid"], "2026-12-04")
        self.assertEqual(row["amount"], "190.00")
        self.assertTrue(row["pending"])

    def test_overdue_past_due_day_without_debit(self) -> None:
        ident = _identity()
        overlay = build_overlay(
            [ident],
            {"accounts": [{"transactions": []}]},
            today=date(2026, 12, 20),
        )
        row = overlay["items"][0]
        self.assertEqual(row["status"], "overdue")
        self.assertIsNone(row["amount"])
        self.assertEqual(row["due"], "2026-12-07")

    def test_due_before_due_day_when_unpaid(self) -> None:
        ident = _identity(dueDay=22)
        self.assertEqual(
            row_status(ident, last_paid=None, today=date(2026, 12, 20)),
            "due",
        )

    def test_scheduled_when_due_is_more_than_two_weeks_out(self) -> None:
        ident = _identity(cadence="yearly", dueMonth=3, dueDay=1)
        self.assertEqual(
            row_status(ident, last_paid=None, today=date(2026, 2, 1)),
            "scheduled",
        )

    def test_overlay_does_not_copy_identity_amounts(self) -> None:
        ident = _identity()
        ident["amount"] = "9999.00"
        overlay = build_overlay(
            [ident],
            {"accounts": [{"transactions": []}]},
            today=date(2026, 12, 1),
        )
        self.assertIsNone(overlay["items"][0]["amount"])


class SyncTests(unittest.TestCase):
    def test_txn_window_is_90_days(self) -> None:
        start, end = txn_window(now=1_800_000_000)
        self.assertEqual(end, "1800000000")
        self.assertEqual(start, "1792224000")

    def test_parse_tool_result_reads_mcp_text_json(self) -> None:
        payload = {"accounts": [{"id": "a", "transactions": []}]}
        rpc = {
            "jsonrpc": "2.0",
            "id": 2,
            "result": {
                "content": [{"type": "text", "text": json.dumps(payload)}],
                "isError": False,
            },
        }
        self.assertEqual(parse_tool_result(rpc)["accounts"][0]["id"], "a")

    def test_parse_tool_result_rejects_payload_error(self) -> None:
        rpc = {
            "jsonrpc": "2.0",
            "id": 2,
            "result": {
                "content": [{"type": "text", "text": json.dumps({"error": "fixture"})}],
                "isError": False,
            },
        }
        with self.assertRaises(RuntimeError) as ctx:
            parse_tool_result(rpc)
        self.assertEqual(str(ctx.exception), "deckprism tool error")

    def test_mcp_call_sends_bearer_and_get_transactions(self) -> None:
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from threading import Thread

        seen: list[dict] = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt: str, *args: object) -> None:
                return

            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length).decode() or "{}")
                seen.append(
                    {
                        "path": self.path,
                        "auth": self.headers.get("Authorization"),
                        "session": self.headers.get("Mcp-Session-Id"),
                        "method": body.get("method"),
                        "params": body.get("params"),
                    }
                )
                if body.get("method") == "initialize":
                    payload = {"jsonrpc": "2.0", "id": body.get("id"), "result": {"protocolVersion": "2024-11-05"}}
                    status = 200
                    session = "sess-1"
                elif body.get("method") == "notifications/initialized":
                    self.send_response(202)
                    self.end_headers()
                    return
                else:
                    payload = {
                        "jsonrpc": "2.0",
                        "id": body.get("id"),
                        "result": {
                            "content": [
                                {
                                    "type": "text",
                                    "text": json.dumps({"accounts": [{"transactions": []}]}),
                                }
                            ],
                            "isError": False,
                        },
                    }
                    status = 200
                    session = ""
                raw = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                if session:
                    self.send_header("Mcp-Session-Id", session)
                self.end_headers()
                self.wfile.write(raw)

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_address[1]}/mcp"
            result = mcp_call(
                url,
                "fixture",
                "get_transactions",
                {"start": "1792224000", "end": "1800000000"},
            )
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual(result["accounts"][0]["transactions"], [])
        methods = [row["method"] for row in seen]
        self.assertEqual(methods[0], "initialize")
        self.assertIn("notifications/initialized", methods)
        call = next(row for row in seen if row["method"] == "tools/call")
        self.assertEqual(call["path"], "/mcp")
        self.assertEqual(call["auth"], "Bearer fixture")
        self.assertEqual(call["session"], "sess-1")
        init = next(row for row in seen if row["method"] == "initialize")
        self.assertIsNone(init["session"])
        note = next(row for row in seen if row["method"] == "notifications/initialized")
        self.assertEqual(note["session"], "sess-1")
        self.assertEqual(call["params"]["name"], "get_transactions")
        self.assertEqual(call["params"]["arguments"]["start"], "1792224000")
        self.assertEqual(call["params"]["arguments"]["end"], "1800000000")

    def test_mcp_call_401_fails_closed(self) -> None:
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from threading import Thread

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt: str, *args: object) -> None:
                return

            def do_POST(self) -> None:  # noqa: N802
                self.send_response(401)
                raw = b'{"error":"unauthorized"}'
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_address[1]}/mcp"
            with self.assertRaises(RuntimeError):
                mcp_call(url, "wrong", "healthcheck", {})
        finally:
            server.shutdown()
            server.server_close()

    def test_sync_from_mcp_sets_source_deckprism(self) -> None:
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from tempfile import TemporaryDirectory
        from threading import Thread

        from bills.overlay import sync_once

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt: str, *args: object) -> None:
                return

            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length).decode() or "{}")
                if body.get("method") == "notifications/initialized":
                    self.send_response(202)
                    self.end_headers()
                    return
                if body.get("method") == "tools/call":
                    payload = {
                        "accounts": [
                            {
                                "transactions": [
                                    _txn("Web Authorized Pmt Smud", "-186.40", "2026-12-04", payee="Smud")
                                ]
                            }
                        ]
                    }
                    rpc = {
                        "jsonrpc": "2.0",
                        "id": body.get("id"),
                        "result": {
                            "content": [{"type": "text", "text": json.dumps(payload)}],
                            "isError": False,
                        },
                    }
                else:
                    rpc = {"jsonrpc": "2.0", "id": body.get("id"), "result": {}}
                raw = json.dumps(rpc).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_address[1]}/mcp"
            with TemporaryDirectory() as tmp:
                out = Path(tmp) / "overlay.json"
                overlay = sync_once(
                    SITE / "bills.json",
                    out,
                    mcp_url=url,
                    mcp_token=FIXTURE,
                    now=int(datetime(2026, 12, 20, tzinfo=timezone.utc).timestamp()),
                )
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual(overlay["source"], "deckprism")
        smud = next(item for item in overlay["items"] if item["id"] == "smud")
        self.assertEqual(smud["status"], "paid")
        self.assertEqual(smud["amount"], "186.40")

    def test_sync_without_token_stays_scheduled(self) -> None:
        from tempfile import TemporaryDirectory

        from bills.overlay import sync_once

        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "overlay.json"
            overlay = sync_once(SITE / "bills.json", out, mcp_url="", mcp_token="")
            self.assertEqual(overlay["source"], "identities-only")
            self.assertTrue(out.is_file())
            for item in overlay["items"]:
                self.assertEqual(item["status"], "scheduled")
                self.assertIsNone(item["amount"])

    def test_sync_mcp_error_writes_identities_only(self) -> None:
        from tempfile import TemporaryDirectory

        from bills.overlay import sync_once

        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "overlay.json"
            overlay = sync_once(
                SITE / "bills.json",
                out,
                mcp_url="http://127.0.0.1:1/mcp",
                mcp_token=FIXTURE,
            )
            self.assertEqual(overlay["source"], "identities-only")
            self.assertTrue(out.is_file())
            for item in overlay["items"]:
                self.assertEqual(item["status"], "scheduled")
                self.assertIsNone(item["amount"])

    def test_sync_mcp_error_keeps_last_overlay(self) -> None:
        from tempfile import TemporaryDirectory

        from bills.overlay import sync_once, write_overlay

        prior = {
            "source": "deckprism",
            "updatedAt": 1,
            "items": [
                {
                    "id": "smud",
                    "amount": "186.40",
                    "status": "paid",
                    "lastPaid": 1,
                    "pending": False,
                }
            ],
        }
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "overlay.json"
            write_overlay(out, prior)
            overlay = sync_once(
                SITE / "bills.json",
                out,
                mcp_url="http://127.0.0.1:1/mcp",
                mcp_token=FIXTURE,
            )
            self.assertEqual(overlay["source"], "deckprism")
            smud = next(item for item in overlay["items"] if item["id"] == "smud")
            self.assertEqual(smud["amount"], "186.40")
            self.assertEqual(smud["status"], "paid")
            saved = json.loads(out.read_text())
            self.assertEqual(saved["source"], "deckprism")
            self.assertEqual(saved["items"][0]["amount"], "186.40")


class BillsAuthTests(unittest.TestCase):
    def test_httproute_requires_authentik_on_bills_paths(self) -> None:
        yaml = (ROOT / "deploy/k8s/prod/nojutsu.yaml").read_text()
        self.assertIn("kind: Middleware", yaml)
        self.assertIn("forwardAuth:", yaml)
        self.assertIn("/outpost.goauthentik.io/auth/traefik", yaml)
        self.assertIn("value: /overlay", yaml)
        self.assertIn("value: /bills.json", yaml)
        self.assertIn("value: /bills", yaml)
        self.assertIn("value: /outpost.goauthentik.io", yaml)
        self.assertIn("name: authentik-nojutsu", yaml)
        self.assertNotIn("kith.dataknife.net", yaml)
        overlay_idx = yaml.index("value: /overlay")
        bills_idx = yaml.index("value: /bills.json")
        public_idx = yaml.rindex("value: /")
        self.assertLess(overlay_idx, public_idx)
        self.assertLess(bills_idx, public_idx)
        self.assertIn("extensionRef:", yaml[overlay_idx:public_idx])
        self.assertIn("authentik-nojutsu", yaml[overlay_idx:public_idx])

    def test_board_signs_in_through_authentik_outpost(self) -> None:
        js = (SITE / "app.js").read_text()
        self.assertIn('credentials: "include"', js)
        self.assertIn("/outpost.goauthentik.io/start", js)
        self.assertIn("rd=%2Fbills", js)

    def test_header_has_no_bills_session_chrome(self) -> None:
        html = (SITE / "index.html").read_text()
        chunks = html.split("<header", 1)
        self.assertEqual(len(chunks), 2)
        header = chunks[1].split("</header>", 1)[0]
        self.assertNotIn("Sign in", header)
        self.assertNotIn("sign_out", header)
        self.assertNotIn("data-bills-logout", header)

    def test_bills_sign_out_uses_authentik_outpost(self) -> None:
        js = (SITE / "app.js").read_text()
        self.assertIn("/outpost.goauthentik.io/sign_out", js)
        self.assertIn("data-bills-logout", js)

    def test_bills_idle_is_two_hours_then_sixty_second_warning(self) -> None:
        js = (SITE / "app.js").read_text()
        self.assertIn("2 * 60 * 60 * 1000", js)
        self.assertIn("60 * 1000", js)
        html = (SITE / "index.html").read_text()
        self.assertIn("id=\"bills-idle\"", html)
        self.assertIn("No activity for 2 hours", html)

    def test_needs_sign_in_skips_null_response(self) -> None:
        js = (SITE / "app.js").read_text()
        start = js.index("function needsSignIn")
        body = js[start : js.index("function stopIdle")]
        self.assertIn("if (!response) return false", body)
        refresh = js[js.index("async function refreshOverlay") : js.index("async function staySignedIn")]
        self.assertIn("if (!overlayRes) return", refresh)
        self.assertLess(refresh.index("if (!overlayRes) return"), refresh.index("needsSignIn(overlayRes)"))

    def test_stay_signed_in_locks_when_refresh_rejects(self) -> None:
        js = (SITE / "app.js").read_text()
        body = js[js.index("async function staySignedIn") : js.index("async function boot")]
        self.assertIn("try {", body)
        self.assertIn("await refreshOverlay()", body)
        self.assertIn("lockBills()", body)
        self.assertLess(body.index("catch"), body.index("lockBills()"))

    def test_idle_warning_does_not_sign_out_after_dialog_close(self) -> None:
        js = (SITE / "app.js").read_text()
        body = js[js.index("function showIdleWarning") : js.index("async function refreshOverlay")]
        self.assertIn("idleDialog?.open", body)
        self.assertIn('addEventListener("cancel"', js)

    def test_overlay_calls_deckprism_not_simplefin(self) -> None:
        yaml = (ROOT / "deploy/k8s/prod/nojutsu.yaml").read_text()
        self.assertIn("http://deckprism.deckprism.svc.cluster.local/mcp", yaml)
        self.assertIn("name: DECKPRISM_MCP_TOKEN", yaml)
        self.assertIn("name: deckprism-mcp", yaml)
        self.assertIn("key: mcp-token", yaml)
        self.assertNotIn("SIMPLEFIN_ACCESS_URL_FILE", yaml)
        self.assertNotIn("secretName: simplefin", yaml)
        self.assertNotIn("--access-url-file", yaml)


if __name__ == "__main__":
    unittest.main()
