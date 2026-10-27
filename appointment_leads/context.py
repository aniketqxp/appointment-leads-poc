"""Context the pipeline reads: calendar, contacts, places, preferences, profile cache."""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass
from datetime import datetime
from typing import Optional


def _load(path: str):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@dataclass
class Event:
    id: str
    title: str
    short: str
    emoji: str
    start: datetime
    end: datetime
    place: str          # place id


class Context:
    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        self.prefs = _load(os.path.join(data_dir, "context", "preferences.json"))
        self.now = datetime.fromisoformat(self.prefs["now"])
        self.places = {p["id"]: p for p in _load(os.path.join(data_dir, "context", "places.json"))["places"]}
        self.contacts = _load(os.path.join(data_dir, "contacts.json"))["contacts"]
        self.profiles = _load(os.path.join(data_dir, "profiles.json"))
        self.lead_ids: dict[str, str] = _load(os.path.join(data_dir, "lead_ids.json"))
        cal = _load(os.path.join(data_dir, "calendar.json"))
        self.events = [Event(e["id"], e["summary"], e["extendedProperties"]["private"]["short"],
                             e["extendedProperties"]["private"]["emoji"],
                             datetime.fromisoformat(e["start"]["dateTime"]), datetime.fromisoformat(e["end"]["dateTime"]),
                             e["extendedProperties"]["private"]["placeId"])
                       for e in cal["items"] if e.get("status") == "confirmed"]

    # ------------------------------------------------------------- adapters need these
    def adapter_ctx(self) -> dict:
        book = {}
        for c in self.contacts:
            for hdl in c["handles"]:
                book[hdl.lower()] = c["name"]
        return {"profiles": self.profiles, "address_book": book}

    # ------------------------------------------------------------- people and places
    def contact(self, name: str, handle: str) -> Optional[dict]:
        for c in self.contacts:
            if handle.lower() in (x.lower() for x in c["handles"]) or c["name"] == name:
                return c
        return None

    def place_in_text(self, text: str) -> Optional[str]:
        low = text.lower()
        for pid, p in self.places.items():
            if any(a in low for a in p["aliases"]):
                return pid
        return None

    def travel_min(self, a: Optional[str], b: Optional[str]) -> Optional[int]:
        """Rough city driving time from straight-line distance (stand-in for a Distance Matrix call)."""
        if not a or not b or a not in self.places or b not in self.places:
            return None
        pa, pb = self.places[a]["location"], self.places[b]["location"]
        dlat = math.radians(pb["lat"] - pa["lat"])
        dlng = math.radians(pb["lng"] - pa["lng"])
        x = math.sin(dlat / 2) ** 2 + math.cos(math.radians(pa["lat"])) * math.cos(math.radians(pb["lat"])) * math.sin(dlng / 2) ** 2
        km = 6371 * 2 * math.asin(math.sqrt(x))
        m = self.prefs["travel_model"]
        return round(m["base_min"] + km * m["min_per_km"])

    def events_on(self, day) -> list[Event]:
        return sorted((e for e in self.events if e.start.date() == day), key=lambda e: e.start)
