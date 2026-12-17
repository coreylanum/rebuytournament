import sys
from types import SimpleNamespace

from pokerleague import config, outbound


def test_ses_sender_name_and_reply_to(monkeypatch):
    monkeypatch.setenv("FROM_EMAIL", "poker@example.com")
    monkeypatch.setenv("TREASURER_EMAIL", "treasurer@example.com")
    monkeypatch.setenv("LEAGUE_NAME", "Rebuy Club")
    for var in ("ADMIN_PASSWORD_SECRET_ARN", "SIGNING_KEY_SECRET_ARN", "SITE_URL_PARAM"):
        monkeypatch.delenv(var, raising=False)
    config.settings.cache_clear()
    calls = {}

    class FakeSes:
        def send_email(self, **kwargs):
            calls.update(kwargs)
            return {"MessageId": "abc"}

    monkeypatch.setitem(sys.modules, "boto3", SimpleNamespace(client=lambda name: FakeSes()))
    try:
        assert outbound.send_email(None, "group@example.com", "Hi", "Body") == "ses:abc"
    finally:
        config.settings.cache_clear()
    assert calls["FromEmailAddress"] == "Rebuy Club <poker@example.com>"
    assert calls["ReplyToAddresses"] == ["treasurer@example.com"]
    assert calls["Destination"] == {"ToAddresses": ["group@example.com"]}
