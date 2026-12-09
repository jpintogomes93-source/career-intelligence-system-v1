# Career Intelligence System

Sistema multiagente de apoio à carreira: seis agentes de IA que procuram vagas, escolhem as que combinam com o teu perfil e te preparam para as entrevistas. Corre no teu computador e usa o Claude através do Claude Code.

Esta é uma **cópia para partilha da versão 1**, sem os dados pessoais do autor. As regras em `config/` são exemplos: ajusta-as ao teu perfil.

## Começar aqui

1. **Precisas de:** Windows, uma subscrição **Claude Pro** com o [Claude Code](https://claude.com/claude-code) instalado e uma chave da API do ITJobs (gratuita, pedida ao ITJobs).
2. Prepara o ambiente (secção seguinte).
3. **Cria o teu perfil:** segue `profile/README.md`. Sem ele, os agentes que usam IA não funcionam.
4. Ajusta as regras em `config/`:
   - `prefilter.toml`: que funções e locais passam a triagem;
   - `ranking.toml`: quanto pesa cada critério e o teu salário;
   - `target_companies.toml`: as empresas que queres seguir;
   - `market.toml`: como as vagas são agrupadas por área.
5. Abre a app com **`run_app.bat`** e carrega no botão para fazer a primeira pesquisa.
6. Opcional: liga os alertas de vagas do LinkedIn que recebes no Gmail (ver `secrets/README.md` e a D-010 em `docs/DECISIONS.md`).

Para perceber como funciona, lê `docs/ARCHITECTURE.md` e `docs/DECISIONS.md`.

## Preparar o ambiente (Windows)

1. **Instalar o Python 3.13** (uma vez por computador):
   ```powershell
   winget install Python.Python.3.13 --source winget --accept-source-agreements --accept-package-agreements
   ```
2. **Criar o ambiente virtual** (a pasta `.venv`, onde ficam as bibliotecas deste projeto):
   ```powershell
   python -m venv .venv
   ```
3. **Instalar as bibliotecas:**
   ```powershell
   .venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
4. **Criar a base de dados** (`data/career.db`; pode correr-se várias vezes sem perder dados):
   ```powershell
   .venv\Scripts\python.exe -m agents.common.db
   ```
5. **Segredos:** copiar o `.env.example` para `.env` e preencher as chaves (o `.env` nunca vai para o Git):
   ```powershell
   Copy-Item .env.example .env
   ```

## Correr os testes

```powershell
.venv\Scripts\python.exe -m pytest
```

## App

Faz duplo clique em **`run_app.bat`**. A app abre no browser em http://localhost:8501. Lá vês a shortlist, todas as vagas e as candidaturas, importas vagas à mão e podes correr o pipeline. Ver `app/README.md`.

## Pipeline semanal (o mais simples)

Faz duplo clique em **`run_weekly.bat`**, na pasta do projeto, ou corre:

```powershell
.venv\Scripts\python.exe -m agents.orchestrator.run_weekly
```

Corre por esta ordem o A1 (procurar vagas), o A3 (analisar até 10 vagas), o A2 (investigar até 3 empresas), o A4 (mercado) e o A5 (shortlist). Demora cerca de 20 a 30 minutos.
- O relatório fica em `data/reports/` e o resumo da execução fica em `logs/`.
- Para gastar menos do limite da subscrição Pro, analisa menos vagas: `run_weekly.bat --a3-limit 5`.
- As vagas que o A3 não analisar ficam para a execução seguinte.

Cada agente também pode ser corrido sozinho, como se explica a seguir.

## Procurar vagas (A1)

```powershell
.venv\Scripts\python.exe -m agents.a1_job_finder.run
```

O A1 procura as vagas publicadas desde a última execução (na primeira vez, nos últimos 14 dias), grava-as em `data/career.db`, junta as repetidas e faz a triagem pelo perfil. Demora cerca de 2 a 4 minutos.

As regras da triagem estão em `config/prefilter.toml`. Depois de as alterar, aplica-as às vagas já gravadas sem as voltar a procurar:

```powershell
.venv\Scripts\python.exe -m agents.a1_job_finder.refilter
```

### Alertas do LinkedIn

O A1 lê também os alertas de vagas do LinkedIn que estão na etiqueta do Gmail indicada no `.env` (`GMAIL_LABEL`). A autorização expira ao fim de 7 dias: para a renovar, faz duplo clique em **`authorize_gmail.bat`**. Estas vagas vêm sem o texto do anúncio. Se uma te interessar, abre-a na página **Vagas** da app e cola lá o texto, para ser analisada.

## Analisar vagas (A3)

```powershell
.venv\Scripts\python.exe -m agents.a3_job_intel.run --limit 5
```

Analisa com o LLM as vagas que passaram a triagem, começando pelas melhores. Usa o Claude Code com a subscrição Pro (ver D-009 em `docs/DECISIONS.md`) e conta para o limite de uso da subscrição. Cada vaga leva cerca de 1 minuto. Se o limite for atingido, o A3 para sem erro e continua na próxima execução.

## Investigar empresas (A2)

```powershell
.venv\Scripts\python.exe -m agents.a2_company_intel.run --limit 2
```

Pesquisa na web as empresas das tuas candidaturas e das melhores vagas. Cada relatório serve durante 60 dias.

## Analisar o mercado (A4)

```powershell
.venv\Scripts\python.exe -m agents.a4_market_intel.run
.venv\Scripts\python.exe -m agents.a4_market_intel.run --general "salários de IA em Portugal"
```

O primeiro comando analisa as vagas recolhidas pelo A1. O segundo pesquisa um tema na web.

## Preparar entrevistas (A6)

Abre a app, na página **Entrevistas**, e escolhe uma das tuas candidaturas.

## Criar a shortlist (A5)

```powershell
.venv\Scripts\python.exe -m agents.a5_matchmaker.run
```

Ordena as vagas já analisadas pelo A3 (regras em `config/ranking.toml`), atribui-lhes as categorias A, B e C, pede ao LLM uma explicação de cada recomendação e escreve o relatório em `data/reports/`. Com `--no-explain`, não usa o LLM.

## Licença

Licença MIT (ver `LICENSE`). Podes usar, alterar e partilhar o código, desde que mantenhas o aviso de autoria. A fonte Inter, em `app/static/`, tem a sua própria licença (`InterLICENSE.txt`).
