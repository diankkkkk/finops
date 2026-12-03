#!/usr/bin/env python3
"""
ai_transcribe showcase — turn the call *audio* into the timestamped transcript
that drives the whole demo, in plain SQL.

This closes the loop on the "voice → insight" story: the ElevenLabs voice
recordings (or any call audio) are transcribed with Databricks' `ai_transcribe`
SQL function — no STT service to host — producing speaker-labelled, timestamped
segments, exactly the contract the pipeline consumes.

What it does:
  1. Creates a Unity Catalog Volume for the call audio.
  2. Uploads any local audio clips found in AUDIO_DIR (default data/audio/).
  3. Runs `ai_transcribe` over the Volume and materialises
     <catalog>.<prefix>gold.transcribed_utterances (path, call_id, seq, speaker,
     start/end seconds, speaker_id, text).
  4. Adds an `ai_transcribe` entry to the AI-functions showcase table so the
     console's "AI functions in action" panel shows how it's used.

Robust by design: `ai_transcribe` is a Beta function with limited regional
availability, and this repo ships no audio (only the render manifest). If the
function isn't enabled, or no clips are present, the script still registers the
showcase entry from a captured representative example so the panel always
demonstrates the function — clearly labelled as a captured sample.

Prerequisites for a *live* run (see DEPLOY.md):
  - `ai_transcribe` enabled for the workspace (Previews page) and available in
    your region; English/Spanish during Beta.
  - Audio clips (mp3/wav/flac/opus/m4a) in AUDIO_DIR, named like the manifest:
    call001_seq001_operator.mp3

Usage:
    python3 scripts/10_ai_transcribe.py
"""

import json
import os
import re
import sys

from db import schema_fqn, tfqn
from db import (CATALOG, SCHEMA_PREFIX as SP, GENERATED, cli, esc, grant_sp,
                insert_rows, ok, require, sql, sql_quiet, step, warn)

AUDIO_DIR = os.environ.get("AUDIO_DIR", os.path.join(
    os.path.dirname(GENERATED), "audio"))                 # data/audio by default
VOLUME = tfqn('rag', 'call_audio')
VOLUME_PATH = "/Volumes/" + VOLUME.replace(".", "/")   # works in both schema modes
TRANSCRIBED = f"{tfqn('gold', 'transcribed_utterances')}"
SHOWCASE = f"{tfqn('gold', 'ai_function_demo')}"
AUDIO_EXTS = (".mp3", ".wav", ".flac", ".opus", ".m4a")

# The SQL we display in the console — kept to a single SELECT, like the other
# cards. (The deploy script additionally unpacks result:response.segments to
# populate the transcript table, but that detail isn't needed to show usage.)
SHOWCASE_SQL = ("SELECT ai_transcribe(content) AS transcript "
                "FROM READ_FILES('/Volumes/<catalog>/<schema>/call_audio/', format => 'binaryFile')")


def local_clips():
    """Audio files present locally, if any."""
    if not os.path.isdir(AUDIO_DIR):
        return []
    return sorted(f for f in os.listdir(AUDIO_DIR) if f.lower().endswith(AUDIO_EXTS))


def ensure_volume():
    step(f"Creating audio Volume {VOLUME}")
    sql(f"CREATE SCHEMA IF NOT EXISTS {schema_fqn('rag')}")
    sql(f"CREATE VOLUME IF NOT EXISTS {VOLUME} "
        f"COMMENT 'Synthetic demo call audio for ai_transcribe.'")
    ok("volume ready")


def upload_clips(clips):
    step(f"Uploading {len(clips)} clip(s) to the Volume")
    for f in clips:
        src = os.path.join(AUDIO_DIR, f)
        # `databricks fs cp` writes to the Volume path; --overwrite keeps it idempotent.
        cli(["fs", "cp", src, f"dbfs:{VOLUME_PATH}/{f}", "--overwrite"], timeout=300)
        print(f"    uploaded {f}", flush=True)
    ok("clips uploaded")


def transcribe_to_table():
    """Run ai_transcribe over the Volume into transcribed_utterances.

    Filenames like call001_seq003_customer.mp3 are parsed into call_id/seq/speaker
    so the transcript aligns with the pipeline. Returns (ok, row_count)."""
    step("Running ai_transcribe over the Volume")
    stmt = f"""
    CREATE OR REPLACE TABLE {TRANSCRIBED} AS
    WITH t AS (
      SELECT path, ai_transcribe(content) AS result
      FROM READ_FILES('{VOLUME_PATH}/', format => 'binaryFile')
    ),
    seg AS (
      SELECT
        t.path,
        regexp_extract(t.path, 'call0*([0-9]+)_', 1) AS call_num,
        CAST(regexp_extract(t.path, 'seq0*([0-9]+)', 1) AS INT) AS seq,
        regexp_extract(t.path, '_(operator|customer)', 1) AS speaker,
        s.value:start::DOUBLE       AS start_seconds,
        s.value:end::DOUBLE         AS end_seconds,
        s.value:speaker_id::STRING  AS speaker_id,
        s.value:text::STRING        AS text
      FROM t, LATERAL variant_explode(t.result:response.segments) AS s
    )
    SELECT
      concat('CALL-', lpad(call_num, 3, '0')) AS call_id,
      seq, speaker, start_seconds, end_seconds, speaker_id, text, path
    FROM seg
    """
    okflag, err = sql_quiet(stmt)
    if not okflag:
        warn(f"ai_transcribe unavailable: {err.splitlines()[0][:160]}")
        return False, 0
    n = sql(f"SELECT COUNT(*) FROM {TRANSCRIBED}")[0][0]
    grant_sp(f"TABLE {TRANSCRIBED}")
    ok(f"transcribed {n} segment(s) -> {TRANSCRIBED}")
    return True, int(n)


def sample_from_transcription():
    """A readable input/output pair from a real transcription, if we have one."""
    rows = sql(f"""SELECT text, speaker, seq FROM {TRANSCRIBED}
                   WHERE text IS NOT NULL AND length(text) > 0
                   ORDER BY call_id, seq LIMIT 3""")
    if not rows:
        return None
    out = " · ".join(f"[{r[1]}] {r[0]}" for r in rows)
    return {"input": f"{len(rows)} audio clip(s) in {VOLUME_PATH}/", "output": out}


def sample_from_manifest():
    """Fallback: a representative example built from the render manifest text."""
    path = os.path.join(GENERATED, "elevenlabs_manifest.json")
    example_in = "call001_seq001_operator.mp3 (call audio in a UC Volume)"
    example_out = ("[operator] Good morning, Northbrook Insurance claims team, "
                   "you're speaking to Priya. How can I help?")
    try:
        data = json.load(open(path, encoding="utf-8"))
        clips = data["calls"][0]["clips"]
        first = clips[0]
        example_in = f"{first['audio_file']} (call audio in a UC Volume)"
        example_out = f"[{first['speaker']}] {first['text']}"
    except Exception:
        pass
    return {"input": example_in, "output": example_out}


def register_showcase(live, sample):
    """Insert/replace the ai_transcribe row in the AI-functions showcase table."""
    step("Registering ai_transcribe in the AI-functions showcase")
    # Create the showcase table if 07 hasn't run yet, so this works standalone.
    sql(f"""CREATE TABLE IF NOT EXISTS {SHOWCASE} (
        ord INT, label STRING, function_name STRING, purpose STRING,
        input_text STRING, output_text STRING, sql STRING)""")
    sql(f"DELETE FROM {SHOWCASE} WHERE function_name = 'ai_transcribe'")

    tag = "" if live else "  (captured sample — enable the Beta function + add audio to run live)"
    row = {
        "ord": -1,                       # audio -> text is the first step of the pipeline
        "label": "Transcription",
        "function_name": "ai_transcribe",
        "purpose": ("Transcribe call audio into speaker-labelled, timestamped text "
                    "— the transcript the whole pipeline runs on." + tag),
        "input_text": sample["input"],
        "output_text": sample["output"],
        "sql": SHOWCASE_SQL,
    }
    insert_rows(SHOWCASE, ["ord", "label", "function_name", "purpose",
                           "input_text", "output_text", "sql"], [row], label="ai_transcribe")
    grant_sp(f"TABLE {SHOWCASE}")
    ok("showcase updated")


def main():
    require("CATALOG", "WAREHOUSE_ID")
    print("=" * 64)
    print("BUILD: ai_transcribe showcase (audio -> transcript, in SQL)")
    print("=" * 64)

    ensure_volume()
    clips = local_clips()
    if clips:
        upload_clips(clips)
    else:
        warn(f"no audio clips in {AUDIO_DIR} — see data/audio/README.md to add them")

    live, n = (transcribe_to_table() if clips else (False, 0))
    sample = (sample_from_transcription() if live and n else None) or sample_from_manifest()
    register_showcase(live and bool(n), sample)

    print("\n" + "=" * 64)
    if live and n:
        print(f"ai_transcribe RAN LIVE — {n} segments in {TRANSCRIBED}")
    else:
        print("ai_transcribe registered from a captured sample (no live run).")
        print("To run live: enable the Beta function, drop audio in data/audio/, re-run.")
    print("=" * 64)
    return 0


if __name__ == "__main__":
    sys.exit(main())
