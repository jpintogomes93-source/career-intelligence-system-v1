"""Tests for the Gmail reader, with a fake Gmail API (never the real Gmail)."""

import base64
from datetime import UTC, datetime

import pytest

from agents.a1_job_finder.sources import gmail


def raw_email(date: str, message_id: str) -> str:
    data = (f"From: LinkedIn <jobalerts-noreply@linkedin.com>\r\nSubject: New jobs\r\n"
            f"Message-ID: <{message_id}>\r\nDate: {date}\r\n"
            "Content-Type: text/html; charset=utf-8\r\n\r\n<p>Chatbot Manager</p>\r\n").encode()
    return base64.urlsafe_b64encode(data).decode()


class Call:
    def __init__(self, result):
        self.result = result

    def execute(self):
        return self.result


class FakeGmail:
    """Mimics service.users().labels()/messages() of the Gmail API client."""

    def __init__(self, labels):
        self.labels_data = labels
        self.list_calls = []
        self.messages_data = {
            "m1": raw_email("Mon, 23 Nov 2026 10:00:00 +0000", "new@x"),
            "m2": raw_email("Fri, 20 Nov 2026 10:00:00 +0000", "old@x"),
        }

    def users(self):
        return self

    def labels(self):
        return self

    def messages(self):
        return self

    def list(self, userId, **kwargs):
        if "labelIds" not in kwargs:  # labels().list
            return Call({"labels": self.labels_data})
        self.list_calls.append(kwargs)
        return Call({"messages": [{"id": "m1"}, {"id": "m2"}]})

    def get(self, userId, id, format):
        assert format == "raw"
        return Call({"raw": self.messages_data[id]})


@pytest.fixture
def label(monkeypatch):
    monkeypatch.setenv("GMAIL_LABEL", "Alertas Vagas")


def test_reads_only_messages_with_the_label(label):
    service = FakeGmail([{"id": "INBOX", "name": "INBOX"}, {"id": "Label_7", "name": "Alertas Vagas"}])
    emails = gmail.fetch_alert_emails(datetime(2026, 11, 22, tzinfo=UTC), service=service)
    assert service.list_calls[0]["labelIds"] == ["Label_7"]          # only that label
    assert service.list_calls[0]["q"].startswith("after:")
    assert [e.message_id for e in emails] == ["<new@x>"]             # older email filtered out
    assert "Chatbot Manager" in emails[0].html


def test_label_match_ignores_case_if_needed(label):
    service = FakeGmail([{"id": "Label_7", "name": "alertas vagas"}])
    assert gmail.find_label_id(service, "Alertas Vagas") == "Label_7"


def test_missing_label_is_reported(label):
    with pytest.raises(gmail.GmailConfigError, match="label not found"):
        gmail.fetch_alert_emails(None, service=FakeGmail([{"id": "INBOX", "name": "INBOX"}]))


def test_missing_label_setting(monkeypatch):
    monkeypatch.delenv("GMAIL_LABEL", raising=False)
    assert not gmail.is_configured()
    with pytest.raises(gmail.GmailConfigError):
        gmail.label_name()


def test_only_read_only_permission_is_requested():
    assert gmail.SCOPES == ["https://www.googleapis.com/auth/gmail.readonly"]


def test_not_authorised_gives_clear_message(monkeypatch, tmp_path):
    monkeypatch.setattr(gmail, "TOKEN_PATH", tmp_path / "missing.json")
    with pytest.raises(gmail.GmailConfigError, match="--authorize"):
        gmail.load_credentials()
