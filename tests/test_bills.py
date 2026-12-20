"""House/ranch bill identities and SimpleFIN overlay matching."""

from __future__ import annotations

import json
import re
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

from bills.overlay import accounts_url, build_overlay, match_txn, row_status

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
DOLLAR = re.compile(r"\$\d|\d+\.\d{2}")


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
    def test_accounts_url_pins_version_and_90_day_window(self) -> None:
        url = accounts_url("https://user:pass@example.test/simplefin", now=1_800_000_000)
        self.assertIn("version=2", url)
        self.assertIn("pending=1", url)
        self.assertIn("start-date=1792224000", url)
        self.assertTrue(url.startswith("https://user:pass@example.test/simplefin/accounts?"))

    def test_sync_without_access_url_stays_scheduled(self) -> None:
        from tempfile import TemporaryDirectory

        from bills.overlay import sync_once

        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "overlay.json"
            overlay = sync_once(SITE / "bills.json", None, out)
            self.assertEqual(overlay["source"], "identities-only")
            self.assertTrue(out.is_file())
            for item in overlay["items"]:
                self.assertEqual(item["status"], "scheduled")
                self.assertIsNone(item["amount"])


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


if __name__ == "__main__":
    unittest.main()
