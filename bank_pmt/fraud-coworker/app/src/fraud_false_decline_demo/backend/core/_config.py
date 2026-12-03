from __future__ import annotations

import logging
import sys
from importlib import resources
from pathlib import Path
from typing import ClassVar

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from ..._metadata import app_name, app_slug

# --- Config ---

project_root = Path(__file__).parent.parent.parent.parent.parent
env_file = project_root / ".env"

if env_file.exists():
    load_dotenv(dotenv_path=env_file)


class AppConfig(BaseSettings):
    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_file=env_file,
        env_prefix=f"{app_slug.upper()}_",
        extra="ignore",
        env_nested_delimiter="__",
    )
    app_name: str = Field(default=app_name)

    @property
    def static_assets_path(self) -> Path:
        return Path(str(resources.files(app_slug))).joinpath("__dist__")

    def __hash__(self) -> int:
        return hash(self.app_name)


# --- Logger ---

logger = logging.getLogger(app_name)


class _AppStderr(logging.Handler):
    """The handler configure_app_logging installs. It writes to sys.stderr at each emit (not the stream it was built with),
    so a replaced stderr, as a test capture or a log redirect makes, still receives the lines. Its type marks it as ours."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            sys.stderr.write(self.format(record) + "\n")
            sys.stderr.flush()
        except Exception:
            self.handleError(record)


def configure_app_logging() -> None:
    """Send this app's INFO lines to stderr, where `databricks apps logs` reads them. The app logger had no handler and
    the root logger drops below WARNING, so every INFO line was lost. Only this logger changes; library levels stay, and
    records still propagate, so a root handler (a test's caplog, a log shipper) sees them too. The stderr handler is added
    only when no root handler already prints INFO, so a line is never printed twice."""
    if any(isinstance(h, _AppStderr) for h in logger.handlers):
        return
    logger.setLevel(logging.INFO)
    if any(h.level <= logging.INFO for h in logging.getLogger().handlers):
        return
    handler = _AppStderr()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logger.addHandler(handler)


# The approve-path timer lives in live/timing.py (dependency-free; the gate jobs import live/* without this module's
# server stack). Re-exported here for the app's own callers.
from ..live.timing import elapsed as elapsed  # noqa: E402
