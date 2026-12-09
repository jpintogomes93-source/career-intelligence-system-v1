# secrets/

Ficheiros de autorização. **O conteúdo desta pasta nunca vai para o Git** (só este README).

| Ficheiro | O que é |
|---|---|
| `gmail_client_secret.json` | A credencial "OAuth client" criada no Google Cloud (descarregada pelo utilizador) |
| `gmail_token.json` | A autorização dada pelo utilizador no browser. É criada pelo comando `python -m agents.a1_job_finder.sources.gmail --authorize` |

A autorização expira ao fim de 7 dias. Para a renovar, faz duplo clique em `authorize_gmail.bat`.

Para retirar o acesso ao Gmail: apaga o `gmail_token.json` e remove a app em https://myaccount.google.com/permissions.
