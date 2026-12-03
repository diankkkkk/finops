"""G1, "Ask about this": the Genie Conversation API on one space, as the signed-in user.

Identity: the user's `x-forwarded-access-token` header, through the kit's fail-closed OBO policy. No token,
or one the workspace will not take, raises (401 `user_identity_required`). There is no path to the app
service principal: `user_client(..., allow_service_principal=False)` is the only client this module builds,
and the service client is held only for its host. The question body carries no token.

Genie writes the SQL and runs it on the space's warehouse under the user's own grants. The panel shows
Genie's text, the SQL it ran and the rows it got. The app adds no numbers of its own.
"""

from __future__ import annotations

import json
import os
from collections.abc import AsyncGenerator, Callable, Mapping
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path
from typing import Annotated, Any, Protocol, TypeAlias

from fastapi import Depends, FastAPI, Request
from fins_coworker import IdentityConfig, OBOIdentity, OBOIdentityPolicy
from fins_coworker.identity import InvalidUserIdentityError

from ..core._base import LifespanDependency
from ..core._config import logger
from ..live import startup, warehouse
from ..live.warehouse import UserIdentityRequired
from ..models import GenieAnswerOut, GenieQueryOut, GenieSpaceOut

SPACE_ENV = "FRAUD_DEMO_GENIE_SPACE"
# "Fraud Chargebacks and Score Source Analysis" in fevm-disputes-demo. Never the other fraud space.
DEFAULT_SPACE = "01f1d70a094a1c72a68eaf8793d9f7fe"  # the governed bank's space (src/genie/apply_space.py --create, 2026-11-02)
# Mock mode only: links built from it are placeholders. Live mode uses the app's DATABRICKS_HOST.
DEFAULT_HOST = "https://workspace.example.com"
CLOSING_QUESTION = (
    "Which approved transactions came back as fraud chargebacks, and which score source would have caught them?"
)
# The chips match trusted questions in the space word for word (src/genie/space.json), so each runs its
# reviewed SQL. Only the closing question has a mock recording.
SUGGESTIONS = [
    CLOSING_QUESTION,
    "What changed in routing, and who approved it?",
    "Did fraud catch hold for the hero cohort when the issuer model decides?",
]
MAX_ROWS = 50
FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "genie_answers.json"
MOCK_MISS = ("Mock mode has a recorded answer for the suggested question only. "
             "In live mode this question goes to the Genie space.")


def _user_client(**kwargs: Any) -> Any:
    # Looked up at call time, so the warehouse module's one client seam covers Genie too.
    return warehouse._workspace_client(**kwargs)


class GenieError(RuntimeError):
    """Genie did not answer (failed message, no access to the space, a timeout). Shown as a plain error."""


def space_url(host: str, space_id: str) -> str:
    return f"{host.rstrip('/')}/genie/rooms/{space_id}"


def _norm(q: str) -> str:
    return " ".join(q.split()).casefold()


class Genie(Protocol):
    mode: str

    def space(self) -> GenieSpaceOut: ...

    def ask(self, identity: OBOIdentity | None, question: str, conversation_id: str | None) -> GenieAnswerOut: ...


class MockGenie:
    """The recorded answer for the closing question (`fixtures/genie_answers.json`), labeled mock."""

    mode = "mock"

    def __init__(self, space_id: str = DEFAULT_SPACE, host: str = DEFAULT_HOST, fixture: Path = FIXTURE):
        self.space_id, self.url = space_id, space_url(host, space_id)
        self._answers = {_norm(a["question"]): a for a in json.loads(fixture.read_text())["answers"]}

    def space(self) -> GenieSpaceOut:
        return GenieSpaceOut(space_id=self.space_id, space_url=self.url, suggestions=SUGGESTIONS, data_mode="mock")

    def ask(self, identity: OBOIdentity | None, question: str, conversation_id: str | None) -> GenieAnswerOut:
        a = self._answers.get(_norm(question))
        return GenieAnswerOut(
            space_id=self.space_id, space_url=self.url, conversation_id=None, message_id=None,
            text=a["text"] if a else MOCK_MISS,
            queries=[GenieQueryOut.model_validate(q) for q in a["queries"]] if a else [],
            suggested_questions=a["suggested_questions"] if a else [], source="mock fixture", data_mode="mock",
        )


class LiveGenie:
    mode = "live"

    def __init__(self, service_client: Any, space_id: str, client_factory: Callable[..., Any] | None = None,
                 timeout: timedelta = timedelta(seconds=120)):
        self.space_id, self.url = space_id, space_url(service_client.config.host, space_id)
        self._timeout = timeout
        # The service client is the policy's host source; `allow_service_principal=False` below means it is
        # never the client a Genie call runs on.
        self._policy = OBOIdentityPolicy(
            service_client=service_client, client_factory=client_factory or _user_client,
            config=IdentityConfig(seed_identity="", analysts_group="", admin_group="", fall_closed=True),
        )

    def space(self) -> GenieSpaceOut:
        return GenieSpaceOut(space_id=self.space_id, space_url=self.url, suggestions=SUGGESTIONS, data_mode="live")

    def _user(self, identity: OBOIdentity | None) -> Any:
        token = identity.token_value() if identity is not None else None
        if not token or not token.strip():
            raise UserIdentityRequired("no x-forwarded-access-token on a Genie question")
        return self._policy.user_client(token, allow_service_principal=False)

    def ask(self, identity: OBOIdentity | None, question: str, conversation_id: str | None) -> GenieAnswerOut:
        from databricks.sdk.errors import Unauthenticated

        from ..live.warehouse import raise_if_stale_scopes

        w = self._user(identity)
        try:
            if conversation_id:
                msg = w.genie.create_message_and_wait(self.space_id, conversation_id, question, timeout=self._timeout)
            else:
                msg = w.genie.start_conversation_and_wait(self.space_id, question, timeout=self._timeout)
            return self._answer(w, msg)
        except Unauthenticated:
            raise InvalidUserIdentityError("the workspace did not accept the signed-in-user token") from None
        except GenieError:
            raise
        except Exception as e:  # the SDK's error classes, timeouts, a failed wait
            raise_if_stale_scopes(e)
            logger.warning("genie %s: %s", self.space_id, type(e).__name__)
            raise GenieError(type(e).__name__) from None

    def _answer(self, w: Any, msg: Any) -> GenieAnswerOut:
        status = getattr(msg.status, "value", msg.status)
        if status != "COMPLETED":
            raise GenieError(f"message {status}")
        message_id = msg.message_id or msg.id
        texts: list[str] = []
        queries: list[GenieQueryOut] = []
        suggestions: list[str] = []
        for a in msg.attachments or []:
            if a.text is not None and a.text.content:
                texts.append(a.text.content)
            if a.query is not None and a.query.query:
                queries.append(self._query(w, msg.conversation_id, message_id, a))
            if a.suggested_questions is not None:
                suggestions.extend(a.suggested_questions.questions or [])
        logger.info("genie %s: message %s, %d queries", self.space_id, message_id, len(queries))
        return GenieAnswerOut(
            space_id=self.space_id, space_url=self.url, conversation_id=msg.conversation_id, message_id=message_id,
            text="\n\n".join(texts) or None, queries=queries, suggested_questions=suggestions,
            source="Genie space", data_mode="live",
        )

    def _query(self, w: Any, conversation_id: str, message_id: str, a: Any) -> GenieQueryOut:
        q = a.query
        res = w.genie.get_message_attachment_query_result(self.space_id, conversation_id, message_id, a.attachment_id)
        st = res.statement_response
        columns = [c.name for c in st.manifest.schema.columns] if st and st.manifest and st.manifest.schema else []
        rows = (st.result.data_array or []) if st and st.result else []
        meta = q.query_result_metadata
        row_count = meta.row_count if meta is not None and meta.row_count is not None else len(rows)
        return GenieQueryOut(
            title=q.title, description=q.description, sql=q.query, columns=columns, rows=rows[:MAX_ROWS],
            row_count=row_count, truncated=len(rows) > MAX_ROWS or bool(meta and meta.is_truncated),
        )


def make_genie(mode: str | None = None, env: Mapping[str, str] | None = None) -> Genie:
    env = os.environ if env is None else env
    mode = (mode if mode is not None else env.get("FRAUD_DEMO_DATA", "mock")).strip().lower()
    space_id = env.get(SPACE_ENV) or DEFAULT_SPACE
    if mode == "live":
        # The app SP's client, for its host only (see LiveGenie). The same seam the live startup uses.
        return LiveGenie(startup.service_client(), space_id)
    return MockGenie(space_id, env.get("DATABRICKS_HOST") or DEFAULT_HOST)


class _GenieDependency(LifespanDependency):
    @asynccontextmanager
    async def lifespan(self, app: FastAPI) -> AsyncGenerator[None, None]:
        app.state.genie = make_genie()
        yield

    @staticmethod
    def __call__(request: Request) -> Genie:
        return request.app.state.genie


GenieDep: TypeAlias = Annotated[Genie, Depends(_GenieDependency.__call__)]
