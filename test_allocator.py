"""Run: python test_allocator.py"""
import random
import unittest
from pathlib import Path

import pandas as pd

import allocator as core

DATA = Path(__file__).resolve().parent / "data"


def true_maximum(domains):
    """Largest possible allocation, found by a different algorithm (matching)."""
    owner = {}

    def place(group, seen):
        for value in domains[group]:
            if value not in seen:
                seen.add(value)
                if value not in owner or place(owner[value], seen):
                    owner[value] = group
                    return True
        return False

    return sum(place(g, set()) for g in domains)


class AllocatorTest(unittest.TestCase):
    def check(self, groups, kits, flexible):
        r = core.allocate(groups, kits, flexible)
        used = [(a["time_slot"], a["kit_id"]) for a in r.allocated]
        self.assertEqual(len(used), len(set(used)), "a kit was given twice")
        g_by_id = groups.set_index("group_id")
        k_by_id = kits.set_index("kit_id")
        for a in r.allocated:
            g, k = g_by_id.loc[a["group_id"]], k_by_id.loc[a["kit_id"]]
            self.assertLessEqual(core.tool_set(g["required_tools"]), core.tool_set(k["tools"]))
            self.assertEqual(k["status"], "available")
            if not flexible:
                self.assertEqual(a["time_slot"], g["time_slot"])
        self.assertEqual(len(r.allocated) + len(r.unallocated), len(groups))
        if not r.limit_hit:
            best = true_maximum(core.build_domains(
                groups.to_dict("records"), kits.to_dict("records"), flexible))
            self.assertEqual(len(r.allocated), best)
        return r

    def test_datasets(self):
        for prefix in ("", "demo_"):
            groups = core.load_groups(DATA / f"{prefix}groups.csv")
            kits = core.load_kits(DATA / f"{prefix}kits.csv")
            for flexible in (False, True):
                r = self.check(groups, kits, flexible)
                self.assertFalse(r.limit_hit)

    def test_random_data(self):
        rng = random.Random(1)
        tools = list("ABCDEF")
        for _ in range(200):
            kits = pd.DataFrame([[f"K{i}", "", ";".join(rng.sample(tools, rng.randint(2, 5))),
                                  rng.choice(["available"] * 4 + ["maintenance"])]
                                 for i in range(rng.randint(1, 5))], columns=core.KIT_COLUMNS)
            groups = pd.DataFrame([[f"G{i}", "x", ";".join(rng.sample(tools, rng.randint(1, 3))),
                                    "ANY", f"Slot-{rng.randint(1, 3)}"]
                                   for i in range(rng.randint(1, 9))], columns=core.GROUP_COLUMNS)
            self.check(groups, kits, rng.random() < 0.5)


if __name__ == "__main__":
    unittest.main()
