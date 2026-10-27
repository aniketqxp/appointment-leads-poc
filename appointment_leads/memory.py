"""Past decisions per person, used for a simple yes-rate (shown in leads.json, not on the page)."""
from __future__ import annotations

import json
import os
from collections import defaultdict


class Memory:
    def __init__(self, data_dir: str):
        with open(os.path.join(data_dir, "memory", "decision_history.json"), encoding="utf-8") as f:
            self.rows = json.load(f)["decisions"]
        self.by_person: dict[str, list[dict]] = defaultdict(list)
        for r in self.rows:
            self.by_person[r["person"]].append(r)

    def summary(self, person: str) -> dict:
        rs = self.by_person.get(person, [])
        mine = [r for r in rs if r["decision"] in ("yes", "no")]
        return {"past_plans": len(rs), "you_said_yes": sum(r["decision"] == "yes" for r in mine), "you_decided": len(mine),
                "they_cancelled": sum(r["decision"] == "cancelled_by_them" for r in rs)}
