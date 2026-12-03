"""Databricks Whisper speech-to-text boundary for verification-call audio."""
from __future__ import annotations

import base64
import json
import re
from typing import Any

from pydantic import BaseModel, Field


class _Turn(BaseModel):
    speaker: str = Field(pattern="^(Meridian|Walter)$")
    text: str = Field(min_length=1)


class _AttributedTranscript(BaseModel):
    turns: list[_Turn] = Field(min_length=1)


class DatabricksTranscriber:
    def __init__(self, workspace: Any, endpoint: str, attribution_endpoint: str):
        self.workspace = workspace
        self.endpoint = endpoint
        self.attribution_endpoint = attribution_endpoint

    async def transcribe(self, audio: bytes, mime_type: str, context: str) -> str:
        import asyncio
        return await asyncio.to_thread(self._invoke, audio, mime_type, context)

    def _invoke(self, audio: bytes, mime_type: str, context: str) -> str:
        encoded = base64.b64encode(audio).decode("ascii")
        response = self.workspace.api_client.do(
            "POST", f"/serving-endpoints/{self.endpoint}/invocations",
            body={"inputs": [encoded]},
        )
        predictions = response.get("predictions") if isinstance(response, dict) else None
        if not isinstance(predictions, list) or not predictions:
            raise RuntimeError("Whisper endpoint returned no predictions")
        prediction = predictions[0]
        text = str(prediction.get("text", "") if isinstance(prediction, dict) else prediction).strip()
        if not text:
            return ""
        if text.lower().startswith("transcription error"):
            raise RuntimeError(text)
        return self._attribute_speakers(text, context)

    def _attribute_speakers(self, text: str, context: str = "") -> str:
        """Label Whisper's words as turns without replacing them with a script."""
        from databricks.sdk.service.serving import ChatMessage, ChatMessageRole

        # Use the serving API directly. LangChain autologging would otherwise publish this
        # formatting-only call as a standalone agent trace that the Agent Ledger ingests.
        response = self.workspace.serving_endpoints.query(
            name=self.attribution_endpoint,
            messages=[ChatMessage(
                role=ChatMessageRole.USER,
                content=(
                    "Format speech recognition from a recorded two-person bank verification call. "
                    "The bank representative is Meridian and the customer is Walter. Meridian asks "
                    "the verification questions; Walter answers them. Skyler, Walter Jr, Flynn, clinics, "
                    "and committee members may be discussed but are not speakers. This may be a rolling "
                    "audio window that starts or ends in the middle of a sentence. Use the prior live "
                    "transcript below to determine whether the opening words continue its final speaker. "
                    "Do not switch speakers merely because a sentence crosses an audio-window boundary. "
                    "Split the new Whisper text into natural speaker turns and identify the speaker. Preserve every recognized "
                    "word in the same order. Do not correct, summarize, add, or remove content. "
                    "Return valid JSON only, with this shape: "
                    '{"turns":[{"speaker":"Meridian|Walter","text":"exact recognized words"}]}. '
                    f"\n\nPrior live transcript (context only; do not include it in the output):\n"
                    f"{context or '[none]'}\n\nNew Whisper text to format:\n{text}"
                ),
            )],
            temperature=0,
        )
        choices = response.choices or []
        if not choices or not choices[0].message or not choices[0].message.content:
            raise RuntimeError("Speaker attribution endpoint returned no content")
        content = choices[0].message.content.strip()
        if content.startswith("```"):
            content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content, flags=re.IGNORECASE)
        attributed = _AttributedTranscript.model_validate(json.loads(content))
        source_words = re.findall(r"[\w$]+", text.casefold())
        output_words = re.findall(
            r"[\w$]+", " ".join(turn.text for turn in attributed.turns).casefold(),
        )
        if output_words != source_words:
            raise RuntimeError("Speaker attribution changed the Whisper transcript")
        return "\n".join(
            f"{'REPRESENTATIVE' if turn.speaker == 'Meridian' else 'WALTER'}: {turn.text}"
            for turn in attributed.turns
        )
