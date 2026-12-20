"""Catalog and members JSON are the Nojutsu source of truth."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"


def _load(name: str) -> dict:
    return json.loads((SITE / name).read_text())


class CatalogTests(unittest.TestCase):
    def test_members_have_unique_ids(self) -> None:
        doc = _load("members.json")
        ids = [m["id"] for m in doc["members"]]
        self.assertTrue(ids)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(m.get("name") for m in doc["members"]))

    def test_catalog_paths_have_targets(self) -> None:
        doc = _load("catalog.json")
        self.assertTrue(doc["paths"])
        for path in doc["paths"]:
            self.assertTrue(path["id"])
            self.assertTrue(path["title"])
            self.assertTrue(path["target"])

    def test_catalog_item_owners_exist(self) -> None:
        members = {m["id"] for m in _load("members.json")["members"]}
        catalog = _load("catalog.json")
        item_ids: list[str] = []
        for section in catalog["sections"]:
            self.assertTrue(section["id"])
            for item in section["items"]:
                item_ids.append(item["id"])
                self.assertTrue(item["name"])
                self.assertTrue(item["status"])
                for owner in item.get("owners") or []:
                    self.assertIn(owner, members)
                for task in item.get("tasks") or []:
                    self.assertTrue(task["id"])
                    self.assertTrue(task["text"])
                    self.assertIsInstance(task["done"], bool)
        self.assertEqual(len(item_ids), len(set(item_ids)))

    def test_catalog_has_no_placeholder_copy(self) -> None:
        raw = (SITE / "catalog.json").read_text().lower()
        self.assertNotIn("example seed", raw)
        self.assertNotIn("example goal", raw)
        self.assertNotIn("lorem ipsum", raw)
        self.assertNotIn("replace with a real", raw)


if __name__ == "__main__":
    unittest.main()
