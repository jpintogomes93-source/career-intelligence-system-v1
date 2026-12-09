# secrets/

Authorisation files. **Nothing in this folder goes to Git** (only this README).

| File | What it is |
|---|---|
| `gmail_client_secret.json` | The "OAuth client" credential created in Google Cloud (downloaded by the user) |
| `gmail_token.json` | The authorisation the user gives in the browser. It is created by the command `python -m agents.a1_job_finder.sources.gmail --authorize` |

The authorisation expires after 7 days. To renew it, double-click `authorize_gmail.bat`.

To remove access to Gmail: delete `gmail_token.json` and remove the app at https://myaccount.google.com/permissions.
