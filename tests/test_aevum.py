import ast
import copy
import json
import tempfile
import unittest
from pathlib import Path

import aevum


class AevumTests(unittest.TestCase):
    def fixture(self):
        state = {
            "organism_id": aevum.IDENTITY,
            "tick": 2877,
            "event_chain": {"seq": 0, "last_hash": "0" * 64},
            "living_semantics": {"logical_time": 2877},
            "body": {"organs": [{"symbol": g} for g in aevum.GLYPHS[:10]]},
            "memory": {},
            "language": {},
        }
        state["substrate"] = aevum.seed_substrate(state, 1000)
        return state

    def test_resource_stock_changes_and_ledger_always_balances(self):
        x = self.fixture()["substrate"]
        initial = x["q"]
        observed = {initial}
        for _ in range(1500):
            aevum.turn(x, x["t"])
            observed.add(x["q"])
            self.assertEqual(x["q"], x["flux"]["base"] + x["flux"]["in"] - x["flux"]["out"])
        aevum.validate_substrate(x)
        self.assertGreater(len(observed), 10)
        self.assertNotEqual(initial, x["q"])
        self.assertEqual(1500, x["n"])
        self.assertGreater(len(x["grammar"]), 0)
        self.assertGreater(len(x["z"]), 0)

    def test_replay_is_deterministic(self):
        left = self.fixture()["substrate"]
        right = copy.deepcopy(left)
        for _ in range(300):
            aevum.turn(left, left["t"])
            aevum.turn(right, right["t"])
        self.assertEqual(left, right)

    def test_structure_has_no_fixed_unit_count_boundary(self):
        x = self.fixture()["substrate"]
        unit = copy.deepcopy(x["u"][0])
        x["u"] = []
        for index in range(137):
            clone = copy.deepcopy(unit)
            clone["i"] = f"large-{index}"
            clone["q"] = 1 + index % 3
            x["u"].append(clone)
        x["q"] = aevum.resource_total(x)
        x["flux"] = aevum.resource_ledger(x["q"])
        x["f"] = aevum.field_metrics(x)
        aevum.validate_substrate(x)
        aevum.turn(x, x["t"])
        aevum.validate_substrate(x)

    def test_single_unit_can_develop_without_a_minimum_count(self):
        x = self.fixture()["substrate"]
        x["u"] = [x["u"][0]]
        x["u"][0]["q"] = 1000
        x["q"] = 1000
        x["flux"] = aevum.resource_ledger(1000)
        x["f"] = aevum.field_metrics(x)
        for _ in range(20):
            aevum.turn(x, x["t"])
        aevum.validate_substrate(x)
        self.assertGreaterEqual(len(x["u"]), 1)

    def test_v1_and_v2_migrations_preserve_identity_and_current_stock(self):
        state = self.fixture()
        state["substrate"] = {
            "v": 1,
            "n": 9,
            "t": 1000,
            "u": [{"i": f"u{i}", "s": aevum.GLYPHS[i], "q": i + 3, "p": i + 1} for i in range(8)],
            "z": ["●◇"],
        }
        expected = sum(u["q"] for u in state["substrate"]["u"])
        x = aevum.migrate_v1(state, 1000)
        self.assertEqual(aevum.IDENTITY, state["organism_id"])
        self.assertEqual(3, x["v"])
        self.assertEqual(9, x["n"])
        self.assertEqual(expected, x["q"])
        aevum.validate_substrate(x)
        x["v"] = 2
        x.pop("flux")
        migrated = aevum.migrate_v2(state)
        self.assertEqual(expected, migrated["q"])
        aevum.validate_substrate(migrated)

    def test_wake_persists_a_verified_continuity_extension(self):
        state = self.fixture()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "state").mkdir()
            (root / "evidence").mkdir()
            anchor = {
                "event_count": 0,
                "last_hash": "0" * 64,
                "organism_id": aevum.IDENTITY,
                "schema": "test",
                "tick": state["tick"],
            }
            (root / "state/organism.json").write_text(json.dumps(state))
            (root / "evidence/continuity-anchor.json").write_text(json.dumps(anchor))
            (root / "evidence/events.jsonl").write_text("")
            updated, cycles, _ = aevum.wake(root, 2500, 32)
            self.assertGreater(cycles, 0)
            self.assertLessEqual(cycles, 32)
            self.assertEqual(aevum.IDENTITY, updated["organism_id"])
            self.assertTrue(aevum.verify_events(root / "evidence/events.jsonl"))
            n, h = aevum.event_head(root / "evidence/events.jsonl")
            self.assertEqual(updated["event_chain"], {"seq": n, "last_hash": h})

    def test_interpreter_has_no_external_model_dependency_or_fixed_resource_constants(self):
        allowed = {"argparse", "fcntl", "hashlib", "json", "math", "os", "tempfile", "time", "pathlib", "typing", "__future__"}
        source = Path(aevum.__file__).read_text()
        tree = ast.parse(source)
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        self.assertLessEqual(imported, allowed)
        self.assertNotIn("RESOURCE=", source)
        self.assertNotIn("MIN_UNITS=", source)
        self.assertNotIn("MAX_UNITS=", source)


if __name__ == "__main__":
    unittest.main()
