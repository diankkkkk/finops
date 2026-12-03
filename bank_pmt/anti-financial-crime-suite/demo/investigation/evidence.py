"""Click-to-source citations — resolve an ``evidence_id`` to its source and the exact region to highlight.

Real AFC evidence isn't plain text: a Secretary-of-State filing is a PDF, an alias ledger is a scan
(image), a source-of-funds statement is a call (audio). So a citation opens the actual artifact —
PDF/image with a highlight BOX over the cited region, or the real call audio seeked to the moment the
subject states the number. Regions/offsets come from the seeded ``evidence_manifest`` (captured when the
artifacts were drawn), and every artifact is hash-verified against the staged Volume file, so the source
is provably the one the agent read.
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging

logger = logging.getLogger(__name__)


class EvidenceResolver:
    def __init__(self, settings, sql_runner, ws):
        self.t = settings.t
        self.sql = sql_runner
        self.ws = ws
        self._manifest_cache: dict[str, dict] | None = None

    def manifest(self) -> dict[str, dict]:
        if self._manifest_cache is None:
            rows = self.sql(
                f"SELECT evidence_id, artifact_name, mime_type, artifact_path, display_path, sha256, "
                f"length, region_json, audio_offset, highlight_label FROM {self.t('evidence_manifest')}", [])
            self._manifest_cache = {r["evidence_id"]: r for r in rows}
        return self._manifest_cache

    def resolve(self, evidence_id: str) -> dict:
        """Return the citation payload: for text, the source + char spans; for PDF/image, a base64
        display render + a highlight region box; for audio, the seek offset. Fail-loud on unknown id or
        a hash mismatch — never render a source that doesn't match what was staged."""
        entry = self.manifest().get(evidence_id)
        if not entry:
            raise KeyError(f"unknown evidence_id {evidence_id!r}")
        mime = entry.get("mime_type") or "text/plain"
        region = json.loads(entry["region_json"]) if entry.get("region_json") else None
        base = {"evidence_id": evidence_id, "artifact_name": entry["artifact_name"], "mime_type": mime,
                "sha256": entry["sha256"], "region": region,
                "highlight_label": entry.get("highlight_label"), "audio_offset": entry.get("audio_offset")}

        if mime == "audio/mp4":
            # audio: verify + return the raw endpoint to stream from; the drawer seeks to audio_offset
            self._verify(entry["artifact_path"], entry["sha256"])
            return {**base, "kind": "audio"}
        if mime == "application/pdf" or mime.startswith("image/"):
            # binary display surface (PDF→PNG render, or the image itself) as base64 for the drawer
            display = entry.get("display_path") or entry["artifact_path"]
            data = self._read_bytes(display)
            self._verify_bytes(self._read_bytes(entry["artifact_path"]), entry["sha256"])  # verify the ORIGINAL
            b64 = base64.b64encode(data).decode("ascii")
            return {**base, "kind": "image", "display_mime": "image/png",
                    "display_b64": b64, "download_name": entry["artifact_name"]}
        # text: source + char-offset highlights (region_json holds [{start,end,label}])
        text = self._read_bytes(entry["artifact_path"]).decode("utf-8")
        self._verify_bytes(text.encode("utf-8"), entry["sha256"])
        return {**base, "kind": "text", "source_text": text,
                "highlights": region if isinstance(region, list) else []}

    def _read_bytes(self, path: str) -> bytes:
        resp = self.ws.files.download(path)
        data = resp.contents.read()
        return data if isinstance(data, (bytes, bytearray)) else str(data).encode("utf-8")

    def _verify(self, path: str, expected: str) -> None:
        self._verify_bytes(self._read_bytes(path), expected)

    def _verify_bytes(self, data: bytes, expected: str) -> None:
        got = hashlib.sha256(data).hexdigest()
        if got != expected:
            raise ValueError(f"evidence content hash mismatch (expected {expected}, got {got}) — "
                             f"the staged artifact does not match the manifest")

    def raw(self, evidence_id: str) -> tuple[bytes, str, str]:
        """Return (bytes, mime, filename) of the ORIGINAL artifact — for audio streaming / PDF download."""
        entry = self.manifest().get(evidence_id)
        if not entry:
            raise KeyError(evidence_id)
        return (self._read_bytes(entry["artifact_path"]), entry.get("mime_type") or "application/octet-stream",
                entry["artifact_name"])
