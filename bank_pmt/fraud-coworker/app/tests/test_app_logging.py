"""The app's INFO lines reach stderr (where `databricks apps logs` reads them) once, and the approve steps time themselves."""

import io
import logging

from fraud_false_decline_demo.backend.core import _config


class _Collect(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.lines: list[logging.LogRecord] = []

    def emit(self, record):
        self.lines.append(record)


def test_the_app_logger_emits_info_to_stderr_once_and_still_propagates(capsys, monkeypatch):
    monkeypatch.setattr(logging.getLogger(), "handlers", [])  # a bare process: the root prints nothing
    monkeypatch.setattr(_config.logger, "handlers", [])
    _config.configure_app_logging()
    _config.configure_app_logging()  # a second start adds no second handler
    marked = [h for h in _config.logger.handlers if isinstance(h, _config._AppStderr)]
    assert len(marked) == 1 and _config.logger.level == logging.INFO and _config.logger.propagate is True
    _config.logger.info("approve probe")
    assert "INFO fraud-false-decline-demo: approve probe" in capsys.readouterr().err


def test_no_stderr_handler_is_added_when_the_root_already_prints_info(monkeypatch):
    monkeypatch.setattr(_config.logger, "handlers", [])
    monkeypatch.setattr(logging.getLogger(), "handlers", [logging.StreamHandler(io.StringIO())])
    _config.configure_app_logging()
    assert not any(isinstance(h, _config._AppStderr) for h in _config.logger.handlers)


def test_caplog_sees_app_info_when_the_app_is_imported_first(caplog):
    import fraud_false_decline_demo.backend.app  # noqa: F401  configures the app logger at import

    with caplog.at_level(logging.INFO, logger=_config.logger.name):
        _config.logger.info("caplog probe")
    assert "caplog probe" in caplog.text


def test_an_elapsed_step_logs_one_line_with_its_milliseconds():
    seen = _Collect()
    _config.logger.addHandler(seen)
    try:
        with _config.elapsed("approve probe step", "prop-1"):
            pass
    finally:
        _config.logger.removeHandler(seen)
    assert len(seen.lines) == 1
    assert seen.lines[0].getMessage().startswith("approve probe step prop-1: ")
    assert seen.lines[0].getMessage().endswith(" ms")
