# Call audio (for `ai_transcribe`)

Drop rendered call-audio clips here to transcribe them with the Databricks
`ai_transcribe` SQL function via `scripts/10_ai_transcribe.py`.

This folder is intentionally empty in the repo — the demo ships **no audio**, only
the render manifest (`data/generated/elevenlabs_manifest.json`). Add clips here (or
point `AUDIO_DIR` at another folder) and re-run the script to transcribe for real.

## How to produce clips

Render the manifest in ElevenLabs (or any TTS), **one file per utterance**, named to
match the manifest so the transcript aligns with the pipeline:

```
call001_seq001_operator.mp3
call001_seq002_customer.mp3
...
```

- Formats supported by `ai_transcribe`: **mp3, wav, flac, opus, m4a**.
- Use stock en-GB voices only — do not clone a real person's voice.
- Tag the files as **synthetic demo audio**; they must never be mistaken for real
  recorded calls.

## Then

```bash
python3 scripts/10_ai_transcribe.py
```

It creates a UC Volume, uploads these clips, runs `ai_transcribe` over them, and
writes the speaker-labelled, timestamped segments to
`<catalog>.<prefix>gold.transcribed_utterances`. See [DEPLOY.md](../../DEPLOY.md) for
the Beta enablement prerequisite.
