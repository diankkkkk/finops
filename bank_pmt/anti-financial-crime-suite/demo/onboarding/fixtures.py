"""Authoritative fixture registry with mandatory content-hash verification."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class Fixture:
    fixture_id: str
    channel: str
    path: Path
    sha256: str
    mime_type: str
    business_day: int
    trigger: str

    def bytes(self) -> bytes:
        data = self.path.read_bytes()
        actual = hashlib.sha256(data).hexdigest()
        if actual != self.sha256:
            raise RuntimeError(
                f"Fixture hash mismatch for {self.fixture_id}: expected {self.sha256}, got {actual}"
            )
        return data


class FixtureRegistry:
    def __init__(self, root: Path):
        manifest_path = root / "manifest.yaml"
        raw: dict[str, Any] = yaml.safe_load(manifest_path.read_text())
        self.root = root
        self._fixtures = {
            row["fixture_id"]: Fixture(
                fixture_id=row["fixture_id"],
                channel=row["channel"],
                path=root / row["path"],
                sha256=row["sha256"],
                mime_type=row["mime_type"],
                business_day=int(row["business_day"]),
                trigger=row["trigger"],
            )
            for row in raw.get("fixtures", [])
        }
        if not self._fixtures:
            raise RuntimeError("Fixture manifest is empty")

    def get(self, fixture_id: str) -> Fixture:
        try:
            return self._fixtures[fixture_id]
        except KeyError as exc:
            raise KeyError(f"Unknown fixture: {fixture_id}") from exc

    def verify_all(self) -> int:
        for fixture in self._fixtures.values():
            fixture.bytes()
        return len(self._fixtures)

    def public_manifest(self) -> list[dict[str, Any]]:
        return [
            {
                "fixture_id": f.fixture_id,
                "channel": f.channel,
                "business_day": f.business_day,
                "trigger": f.trigger,
                "mime_type": f.mime_type,
            }
            for f in self._fixtures.values()
        ]
