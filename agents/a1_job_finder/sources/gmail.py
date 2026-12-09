"""Read job-alert emails from ONE Gmail label, read-only, with the official Gmail API (D-010).

One-time setup (see secrets/README.md and docs/DECISIONS.md D-010):
1. secrets/gmail_client_secret.json  - the OAuth client downloaded from Google Cloud
2. GMAIL_LABEL=<label name> in .env
3. .venv\\Scripts\\python.exe -m agents.a1_job_finder.sources.gmail --authorize
   (opens the browser once; saves secrets/gmail_token.json)

Check it works:
   .venv\\Scripts\\python.exe -m agents.a1_job_finder.sources.gmail

Safety:
- the only permission asked is gmail.readonly: the program CANNOT send, delete,
  move or mark emails as read, even by mistake;
- only messages with the label in GMAIL_LABEL are listed;
- the authorisation files live in secrets/, which Git ignores.
"""

import argparse
import base64
import email
import email.policy
import os
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from email.utils import parsedate_to_datetime

from agents.common.db import PROJECT_ROOT

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
SECRETS_DIR = PROJECT_ROOT / "secrets"
CLIENT_SECRET_PATH = SECRETS_DIR / "gmail_client_secret.json"
TOKEN_PATH = SECRETS_DIR / "gmail_token.json"
MAX_MESSAGES = 200  # safety net per run


@dataclass
class AlertEmail:
    message_id: str
    sender: str
    subject: str
    received_at: datetime | None
    html: str | None
    text: str | None


class GmailConfigError(RuntimeError):
    """Gmail is not set up yet (label, client secret or authorisation missing)."""


def label_name() -> str:
    label = os.getenv("GMAIL_LABEL", "").strip()
    if not label:
        raise GmailConfigError("GMAIL_LABEL is empty in .env")
    return label


def is_configured() -> bool:
    return bool(os.getenv("GMAIL_LABEL", "").strip()) and TOKEN_PATH.exists()


# ------------------------------------------------------------ authorisation
def authorize() -> None:
    """Open the browser once so the user can allow read-only access. Saves the token."""
    from google_auth_oauthlib.flow import InstalledAppFlow

    if not CLIENT_SECRET_PATH.exists():
        raise GmailConfigError(f"Missing {CLIENT_SECRET_PATH.relative_to(PROJECT_ROOT)} (see secrets/README.md)")
    flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRET_PATH), SCOPES)
    credentials = flow.run_local_server(port=0, open_browser=True)
    SECRETS_DIR.mkdir(exist_ok=True)
    TOKEN_PATH.write_text(credentials.to_json(), encoding="utf-8")


def load_credentials():
    from google.auth.exceptions import RefreshError
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    if not TOKEN_PATH.exists():
        raise GmailConfigError("Gmail is not authorised yet: run "
                               "python -m agents.a1_job_finder.sources.gmail --authorize")
    credentials = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)
    if not credentials.valid:
        if credentials.expired and credentials.refresh_token:
            try:
                credentials.refresh(Request())
            except RefreshError:
                raise GmailConfigError("The Gmail authorisation expired or was revoked: double-click "
                                       "authorize_gmail.bat (same as --authorize)") from None
            TOKEN_PATH.write_text(credentials.to_json(), encoding="utf-8")
        else:
            raise GmailConfigError("The Gmail authorisation is not valid: run --authorize again")
    return credentials


def build_service():
    from googleapiclient.discovery import build

    return build("gmail", "v1", credentials=load_credentials(), cache_discovery=False)


# ------------------------------------------------------------------ reading
def find_label_id(service, name: str) -> str:
    labels = service.users().labels().list(userId="me").execute().get("labels", [])
    for match in (lambda l: l["name"] == name, lambda l: l["name"].lower() == name.lower()):
        for label in labels:
            if match(label):
                return label["id"]
    raise GmailConfigError(f"Gmail label not found: {name!r} (check GMAIL_LABEL in .env)")


def fetch_alert_emails(since: datetime | None, service=None) -> list[AlertEmail]:
    """Emails with the label received after `since` (last 14 days if None)."""
    service = service or build_service()
    since = since or datetime.now(UTC) - timedelta(days=14)
    label_id = find_label_id(service, label_name())

    message_ids: list[str] = []
    page_token = None
    while len(message_ids) < MAX_MESSAGES:
        response = service.users().messages().list(
            userId="me", labelIds=[label_id], q=f"after:{int(since.timestamp())}",
            maxResults=100, pageToken=page_token,
        ).execute()
        message_ids += [m["id"] for m in response.get("messages", [])]
        page_token = response.get("nextPageToken")
        if not page_token:
            break

    emails = []
    for message_id in message_ids[:MAX_MESSAGES]:
        raw = service.users().messages().get(userId="me", id=message_id, format="raw").execute()["raw"]
        message = email.message_from_bytes(base64.urlsafe_b64decode(raw), policy=email.policy.default)
        alert = _to_alert(message)
        if alert.received_at is None or alert.received_at > since:
            emails.append(alert)
    return emails


def _to_alert(message: EmailMessage) -> AlertEmail:
    try:
        received = parsedate_to_datetime(message["Date"]).astimezone(UTC) if message["Date"] else None
    except (TypeError, ValueError):
        received = None
    html_part = message.get_body(preferencelist=("html",))
    text_part = message.get_body(preferencelist=("plain",))
    return AlertEmail(
        message_id=(message["Message-ID"] or "").strip(),
        sender=str(message["From"] or ""),
        subject=str(message["Subject"] or ""),
        received_at=received,
        html=html_part.get_content() if html_part else None,
        text=text_part.get_content() if text_part else None,
    )


def main() -> None:
    from dotenv import load_dotenv

    parser = argparse.ArgumentParser(description="Gmail job alerts (read-only).")
    parser.add_argument("--authorize", action="store_true", help="open the browser to allow read-only access")
    args = parser.parse_args()
    load_dotenv(PROJECT_ROOT / ".env")

    if args.authorize:
        authorize()
        print("Authorised. Token saved in secrets/gmail_token.json")
    emails = fetch_alert_emails(None)
    print(f"Label {label_name()!r}: {len(emails)} email(s) in the last 14 days")
    senders = sorted({e.sender for e in emails})
    print("Senders:", senders)


if __name__ == "__main__":
    main()
