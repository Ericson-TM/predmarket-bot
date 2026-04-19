import json
import logging
from io import StringIO

from predmarket_bot.logging_setup import configure_logging, strip_secrets_processor


def test_strip_secrets_processor_removes_sensitive_keys():
    event = {
        "event": "api call",
        "api_key": "sk-ant-secret",
        "authorization": "Bearer xyz",
        "private_key": "PEM...",
        "token": "abc",
        "safe_field": "visible",
    }
    out = strip_secrets_processor(None, None, event)
    assert out["api_key"] == "[REDACTED]"
    assert out["authorization"] == "[REDACTED]"
    assert out["private_key"] == "[REDACTED]"
    assert out["token"] == "[REDACTED]"
    assert out["safe_field"] == "visible"


def test_configure_logging_emits_json(capsys):
    configure_logging("INFO")
    import structlog
    log = structlog.get_logger()
    log.info("test_event", foo="bar", api_key="secret")

    captured = capsys.readouterr()
    parsed = json.loads(captured.out.strip().split("\n")[-1])
    assert parsed["event"] == "test_event"
    assert parsed["foo"] == "bar"
    assert parsed["api_key"] == "[REDACTED]"
