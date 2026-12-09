# Arquitetura do sistema

> **Versão:** 1.0 — **validada pelo utilizador**, exceto a secção 10 (pagamento do LLM, por decidir antes do A3) · **Data:** 23/11/2026
> As decisões principais estão registadas em `docs/DECISIONS.md` (D-003 a D-008).

---

## 1. Visão geral

O sistema é composto por um **orchestrator** e seis **agentes** especializados. Todos usam o **MASTER PROFESSIONAL PROFILE** (`profile/MASTER_PROFILE.md`) como referência principal e partilham informação através de uma **base de dados local** (`data/`).

| Componente | Pasta | Papel | Usa LLM? |
|---|---|---|---|
| Orchestrator | `agents/orchestrator/` | Arranca e coordena o pipeline | **Não** (D-001) |
| A1 — Job Opportunity Finder | `agents/a1_job_finder/` | Recolhe vagas, elimina duplicados e dá uma primeira pontuação | **Não**, na primeira versão (ver 4.1) |
| A2 — Company Intelligence | `agents/a2_company_intel/` | Investiga as empresas das vagas que passam o filtro | Sim, com pesquisa web |
| A3 — Job Intelligence | `agents/a3_job_intel/` | Analisa cada vaga e calcula a compatibilidade (0–100) | Sim |
| A4 — Market Intelligence Analyst | `agents/a4_market_intel/` | Estatísticas e tendências do mercado | Estatísticas em código; relatório com LLM |
| A5 — Opportunity Matchmaker | `agents/a5_matchmaker/` | Junta tudo e produz a shortlist (A/B/C) | Pontuação em código; justificação com LLM |
| A6 — Interview Preparation | `agents/a6_interview_prep/` | Prepara a candidatura e faz entrevistas simuladas | Sim |

**Princípio geral:** o que pode ser feito com regras fixas (filtrar, contar, ordenar, eliminar duplicados) é feito em **código normal**. O LLM só entra onde é preciso **ler e interpretar texto** (anúncios, notícias, relatórios, entrevistas). Isto torna o sistema mais barato, mais previsível e mais fácil de verificar.

---

## 2. Pipeline semanal

O pipeline é **arrancado manualmente pelo utilizador** (decisão D-008), idealmente uma vez por semana, por exemplo à segunda-feira. Há duas formas de o arrancar:
- **Agora:** um comando no terminal (`python -m agents.orchestrator.run_weekly`) ou um atalho com duplo clique (`run_weekly.bat`).
- **Quando a app existir:** um botão "Correr pesquisa". A app mostra também há quantos dias foi a última execução, para servir de lembrete.

Quando é arrancado, o orchestrator executa:

1. **A1** recolhe as oportunidades, elimina duplicados e aplica o pré-filtro.
2. Depois correm, **um a seguir ao outro** (D-012):
   - **A3** (vagas novas);
   - **A2** (só as empresas das tuas candidaturas e das melhores vagas analisadas pelo A3);
   - **A4** (mercado, em modo *Integrated Market Research*, sobre **todas** as vagas recolhidas, incluindo as filtradas).
3. No fim corre o **A5**, que produz a shortlist.

O **A6 não faz parte do pipeline semanal**. Só é ativado quando o utilizador escolhe uma oportunidade na app.

```mermaid
flowchart LR
    S([Arranque manual<br/>pelo utilizador]) --> O[Orchestrator<br/>determinístico]
    O --> A1[A1 Job Finder]
    A1 --> A3[A3 Job Intel]
    A3 --> A2[A2 Company Intel]
    A2 --> A4[A4 Market Intel]
    A4 --> A5[A5 Matchmaker]
    A5 --> SL[(Shortlist)]
    SL --> APP[App local]
    APP -- utilizador escolhe vaga --> A6[A6 Interview Prep]
```

Versão em texto (caso o diagrama não seja apresentado):

```
Arranque manual ─> A1 ─> A3 ─> A2 ─> A4 ─> A5 ─> Shortlist ─> App ─(escolha do utilizador)─> A6
```

**Se um agente falhar:** o orchestrator tenta de novo (até 2 vezes). Se continuar a falhar, regista o erro em `logs/` e na tabela `runs`, e o pipeline continua com o que houver. O A5 assinala na shortlist a informação em falta (por exemplo, "empresa não analisada"), em vez de a inventar.

> **Estado atual (MVP, 2026-11-23):** `agents/orchestrator/run_weekly.py` corre **A1 → A3 → A5, em sequência**. O A2 e o A4 entram mais tarde.
> - Ainda **não repete** os passos que falham. Cada fonte e cada vaga já tratam os seus próprios erros, e uma nova tentativa no A3 gastaria mais do limite da subscrição.
> - **Se o A1 falhar**, a execução fica `failed` e para, porque não há nada para analisar.
> - **Qualquer outro problema** deixa a execução `partial` e o pipeline continua. Exemplos: uma fonte em baixo, uma análise que falhou, o limite da subscrição atingido ou as explicações do A5 em falta.
> - O A3 analisa no máximo `--a3-limit` vagas por execução (10 por omissão). As restantes ficam para a execução seguinte.
> - O resumo é impresso e guardado em `logs/run_<N>.log`.

---

## 3. Tecnologias

| Camada | Escolha | Porquê (em linguagem simples) |
|---|---|---|
| Linguagem | **Python 3.12+** | Fácil de aprender e com boas bibliotecas para dados |
| LLM | **API da Anthropic** (Claude), com a biblioteca oficial `anthropic` | Fecha a lacuna "uso direto de APIs de LLMs". Sem frameworks intermédias (D-003) |
| Modelo | `claude-opus-5-5` por omissão | O modelo atual recomendado. A troca por um modelo mais barato em tarefas simples é uma decisão tua (ver 7) |
| Respostas estruturadas | **Structured outputs** + **Pydantic** | O LLM devolve JSON validado contra um modelo de dados, em vez de texto livre. Evita respostas mal formatadas |
| Pesquisa web | Ferramentas `web_search` / `web_fetch` da própria API | A2, A4 (modo geral) e A6 pesquisam na web sem termos de construir um motor de pesquisa |
| Base de dados | **SQLite** (um ficheiro: `data/career.db`) | Não precisa de servidor, vem incluído no Python e serve para praticar SQL (D-004) |
| Pedidos HTTP às plataformas de vagas | `httpx` | Biblioteca simples para chamar as APIs de emprego |
| Estatísticas (A4) | `pandas` | Contagens, médias e tabelas |
| App local | **Streamlit** | Interfaces web escritas só em Python, sem HTML nem JavaScript (D-007) |
| Arranque do pipeline | **Manual** (comando, atalho `.bat` ou botão na app) | Preferência do utilizador: controlo sobre quando corre e quanto gasta (D-008) |
| Segredos | Ficheiro `.env` + `python-dotenv` | As chaves ficam fora do Git (regra 2 do CLAUDE.md) |
| Testes | `pytest` | Verificar, sem gastar dinheiro em API, que o código faz o que deve |

**Considerado e não escolhido:**
- **Managed Agents da Anthropic** (agentes alojados pela Anthropic): é a opção indicada para agentes que decidem sozinhos os passos durante muito tempo. Aqui o fluxo é fixo (D-001) e cada agente faz uma tarefa bem delimitada. Além disso, cobra o tempo de sessão para além dos tokens, e esconderia precisamente a parte que queres aprender.
- **LangChain, CrewAI e outras frameworks de agentes:** acrescentam uma camada de abstração que dificulta perceber o que se passa. Para um principiante, a API direta é mais clara. Podemos reavaliar mais tarde.

---

## 4. Desenho de cada agente

### 4.1. A1 — Job Opportunity Finder

**Fontes** (D-005: só APIs oficiais ou públicas; nada de scraping que viole os termos das plataformas)

O A1 procura vagas novas **de qualquer empresa**. Há dois tipos de fonte:
- **Pesquisa aberta** (o essencial): procura por palavras-chave e títulos em plataformas com vagas de muitas empresas. Encontra empresas que o utilizador nem conhecia.
- **Empresas-alvo** (complemento): acompanha diretamente as páginas de carreiras de empresas escolhidas pelo utilizador. Serve para apanhar vagas que só aparecem no site da empresa (comum nos fornecedores de IA para CX) e para as ver logo que saem.

| Fonte | Tipo | Acesso | Cobertura | Estado |
|---|---|---|---|---|
| **ITJobs.pt** | Pesquisa aberta | API oficial, com chave (é preciso pedi-la) | Portugal, setor tecnológico | ✅ Usar — pedir a chave já |
| **Himalayas** | Pesquisa aberta | API pública gratuita, com filtro `country=Portugal` | Vagas remotas internacionais que aceitam candidatos em Portugal (~800 por semana) | ✅ Em uso desde 2026-11-23. Pede pausas entre pedidos (bloqueia com o erro 429 se forem demasiado seguidos) |
| **Working Nomads** | Pesquisa aberta | API pública oficial (`/api/exposed_jobs/`), sem chave | Só as cerca de 40 vagas remotas mais recentes, de todas as regiões (cerca de 8 por semana); a região vem em texto livre | ✅ Em uso desde 2026-11-23. Comparado com o Himalayas: só 2 em 37 vagas eram repetidas. O serviço de pesquisa interno do site **não** é usado, porque não é uma API oficial (D-005) |
| **RemoteOK / Remotive** | Pesquisa aberta | APIs públicas gratuitas | Vagas remotas internacionais | ⏸️ Não usadas na V1: em 2026-11-23, a API gratuita do Remotive tinha só 16 vagas (com 24 h de atraso) e o RemoteOK é sobretudo dos EUA |
| **Pesquisa web pelo LLM** | Pesquisa aberta | Ferramenta `web_search` do Claude: procura vagas recentes por função e local, e o resultado é verificado antes de entrar na base de dados | Toda a web indexada, incluindo anúncios publicados no LinkedIn e no Indeed (encontrados através do motor de pesquisa, sem automatizar esses sites) | ⏸️ Depende da decisão sobre o LLM (secção 10); a avaliar depois do A3 |
| **API de agregador de vagas** (baseada no Google for Jobs) | Pesquisa aberta | Serviço pago, com chave | Agrega vários sites de emprego | ⏸️ Avaliar preço, termos e cobertura de Portugal |
| **Greenhouse / Lever / Ashby** | Empresas-alvo | APIs públicas dos *job boards*, sem chave | Páginas de carreiras de empresas concretas | ✅ Usar, com uma **lista de empresas-alvo** mantida pelo utilizador. Que sistema usa cada empresa é **desconhecido** até se verificar |
| **Alertas do LinkedIn no Gmail** | Pesquisa aberta | API oficial do Gmail, só de leitura e só uma etiqueta (D-010) | As vagas dos alertas que o utilizador configurou no LinkedIn (211 em 14 dias). Trazem título, empresa, local e link, **sem o texto do anúncio** | ✅ Em uso desde 2026-12-03. O A3 só as analisa depois de o utilizador colar o texto na app |
| **Importação manual** | Manual | O utilizador cola o link ou o texto de uma vaga na app | Qualquer site (LinkedIn, Indeed, Glassdoor...) | ✅ Usar |
| **LinkedIn / Indeed / Glassdoor (automático)** | — | Sem API pública; o LinkedIn proíbe a recolha automática | — | ❌ Não usar (D-005) |
| **Landing.jobs** | Pesquisa aberta | Não encontrei API oficial | Portugal | ⏸️ Verificar na Fase 5 (RSS ou alertas por email); até lá, manual |
| **Adzuna** | Pesquisa aberta | API oficial | Não encontrei evidência de que cubra Portugal | ⏸️ Verificar na Fase 5 |

⚠️ **Limitação da V1:** as vagas do LinkedIn vêm só dos alertas por email, sem o texto do anúncio. Tirando essas, a pesquisa aberta em Portugal depende sobretudo do ITJobs, que é focado em tecnologia. Funções de CX e suporte publicadas noutros sites podem escapar. As duas fontes "⏸️ a avaliar" de pesquisa aberta existem para fechar esta lacuna.

**Como funciona**
1. Cada fonte tem um pequeno "adaptador" (`sources/itjobs.py`, `sources/greenhouse.py`...) que converte o formato dessa fonte num **formato comum** de vaga.
2. **Identificador único e duplicados** (`normalize.py`, `store.py`):
   - Cada vaga recebe uma chave legível, *empresa | título | local*, por exemplo `devoteam|data scientist|lisboa`.
   - As três partes são normalizadas: minúsculas, sem acentos, sem sufixos legais ("Lda.", "Inc.") e sem marcas como "(m/f)" ou "- Remote".
   - O **local** é "remote" nas vagas remotas e a cidade principal nas restantes, porque cada fonte escreve a localização de forma diferente.
   - A mesma vaga encontrada em duas fontes fica **um só registo**, com duas origens em `job_sources`. A segunda fonte preenche o que faltava na primeira (por exemplo, a descrição).
3. **Consultoras:** a empresa é marcada como consultora se estiver na lista de empresas conhecidas (`config/prefilter.toml` e as empresas-alvo) ou se o anúncio usar uma frase clara, como "our client" ou "para um cliente". Frases vagas ("on behalf of", "outsourcing") não chegam. O caso duvidoso fica **desconhecido** (NULL).
4. **Pré-filtro e primeira pontuação** (`prefilter.py`, em código, sem LLM). As regras estão em `config/prefilter.toml`, que o utilizador pode alterar, e vêm do MASTER_PROFILE (secções 8 e 13).
   - **Nível da função** pelo título, incluindo títulos em português e a regra de *Support Operations*.
   - **Exclusões:**
     - ML Engineer, Data Engineer e Data Scientist;
     - híbrido ou presencial fora da zona de Lisboa e Setúbal;
     - vagas remotas só para outras regiões (por exemplo, "USA only");
     - títulos que pedem uma língua fora do perfil (por exemplo, "Danish speaking").
   - **Títulos genéricos** ("Solutions Engineer", "Implementation Manager", "Technical Account Manager", "Product Owner"): só ficam com o nível se o anúncio tiver pelo menos 2 termos de IA, CX ou suporte. Esta regra foi acrescentada depois de o A3 ter dado 5–30/100 a 10 vagas destas.
   - **Testes de software** (QA Engineer, QA ou test automation) são excluídos. "Support QA" não é excluído.
   - **Vagas sem nível:** passam se o título tiver palavras de IA ou automação e o anúncio tiver pelo menos 2 palavras-chave do perfil, **exceto** se o título for de programação ou testes (*developer*, *engineer*, *QA*...).
   - **Pontuação de 0 a 100**, para ordenar as vagas: pontos pelo nível, pelas palavras-chave do perfil e pelo regime de trabalho; penalização para títulos de júnior ou estágio.
   - **Registo dos motivos:** cada vaga guarda os motivos da decisão em `jobs.prefilter_reasons`, para se poder rever à mão.
   - **Voltar a aplicar a triagem:** `python -m agents.a1_job_finder.refilter` aplica as regras de novo às vagas já gravadas, sem as voltar a procurar.
5. **Desde quando procurar:** desde o início da última execução bem-sucedida, com 24 h de margem, porque algumas fontes publicam com atraso. Na primeira execução, os últimos 14 dias.

> 💬 Porquê sem LLM no A1? Volume: o A1 pode ver centenas de vagas por semana. Uma regra em código é gratuita, instantânea e fácil de ajustar. O limite é posto **baixo** de propósito, para não perder oportunidades de transição; é o A3 quem faz a análise a sério.

### 4.2. A3 — Job Intelligence
- **Uma chamada ao LLM por vaga**, através de `agents/common/llm.py` (`claude -p`, D-009).
  - Recebe o **MASTER_PROFILE** e o anúncio e devolve um JSON validado com Pydantic (`agents/a3_job_intel/models.py`).
  - O JSON separa os **factos** do anúncio (senioridade, regime, localização, línguas, salário e contrato) da **avaliação**: requisitos cumpridos, parciais ou não cumpridos, competências transferíveis, lacunas, dificuldades, sinais de alerta e pontuação de 0 a 100 com justificação.
  - O salário só aparece se estiver no anúncio; caso contrário, fica `null`.
  - O texto vem em português de Portugal.
- **Ordem e limite:**
  - analisa primeiro as vagas com melhor pontuação no pré-filtro;
  - analisa no máximo `--limit` vagas por execução: `python -m agents.a3_job_intel.run --limit 2`;
  - grava cada vaga logo a seguir a ser analisada;
  - se o limite de uso da subscrição for atingido, para sem erro, e as vagas que faltam ficam para a execução seguinte.
- **Custo medido** (2026-11-23, Opus): cerca de 13 000 tokens de entrada e 3 000 de saída por vaga, o equivalente a cerca de 0,12 $ na API paga. Com a subscrição Pro não tem custo extra, mas conta para o limite de uso.
- **Cache:** as instruções e o MASTER_PROFILE ficam juntos nas instruções de sistema, que são iguais em todas as chamadas, por isso o Claude Code pode guardá-los em cache.
- **Batch API:** não está disponível com a opção B (D-009). A análise faz-se uma vaga de cada vez.
- **Chamada ao `claude` mais leve:** pasta temporária vazia, sem ferramentas, sem servidores MCP e sem skills. O custo fixo de cada chamada desce de cerca de 54 000 para cerca de 1 000 tokens.

### 4.3. A2 — Company Intelligence
- Uma chamada por empresa, com `web_search` e `web_fetch` ativos. Devolve o relatório no formato definido no brief, com cada campo marcado como **facto (com fonte)**, **estimativa** ou **desconhecido**.
- **Que empresas:** primeiro as das candidaturas ativas, depois as que têm vagas com compatibilidade ≥ 50. No máximo 3 por execução (`--a2-limit`).
- Um "facto" sem link é marcado pelo código como **sem fonte**.
- A **estabilidade** da empresa (boa, mista, preocupante ou desconhecida) entra no ranking do A5.
- **Não recebe o perfil do utilizador** (D-012).
- **Cache de empresas:** o relatório fica guardado; só volta a ser feito se tiver mais de 60 dias. Isto poupa dinheiro, porque muitas empresas repetem-se de semana para semana.

### 4.4. A4 — Market Intelligence Analyst
- As áreas, a senioridade e as tecnologias são reconhecidas por regras em `config/market.toml`. Os alertas do LinkedIn, as importações manuais e as empresas-alvo ficam fora da amostra, porque foram escolhidos pelo utilizador.
- **Modo Integrated (semanal):** as estatísticas (vagas por área, senioridade, tecnologias, salários anunciados) são calculadas em **Python com pandas** sobre a base de dados. O LLM só escreve a interpretação. Cada relatório indica sempre as fontes, o período, a dimensão da amostra e os duplicados removidos.
- **Modo General (a pedido):** chamado manualmente na app ou na linha de comandos; usa `web_search`. Não depende do MASTER_PROFILE, como pede o brief.
- Como os dados ficam guardados semana após semana, a **evolução ao longo do tempo** sai naturalmente da base de dados.

### 4.5. A5 — Opportunity Matchmaker
- **Ranking em código** (`agents/a5_matchmaker/ranking.py`), com os pesos em `config/ranking.toml`, para poderes ajustá-los na Fase 6. A pontuação final vai de 0 a 100 e é a soma ponderada de 7 componentes:

  | Componente | Peso | Como se calcula |
  |---|---|---|
  | Compatibilidade | 0,40 | A pontuação dada pelo A3 |
  | Interesse estratégico | 0,20 | Nível do perfil (60%) e peso da IA ou da automação na função (40%) |
  | Senioridade | 0,10 | *mid* ou *senior* = 100 |
  | Salário | 0,10 | Comparado com `target_min`, `target_max` e `minimum`. Só se converte o que é claramente anual e em euros; salário mensal, por hora ou noutra moeda conta como **desconhecido**, que é neutro (50 pontos) |
  | Regime de trabalho | 0,10 | Remoto > híbrido > presencial |
  | Empresa | 0,05 | Estabilidade segundo o A2 (neutro se ainda não foi investigada); consultoras ficam um pouco abaixo |
  | Risco | 0,05 | Menos sinais de alerta = melhor |

- **Categorias** (brief):
  - **A:** compatibilidade ≥ 75 e Nível 1 ou 2.
  - **B:** compatibilidade ≥ 50.
  - **C:** Nível 3 (transição), com compatibilidade ≥ 40. O mínimo é mais baixo do que o da B, para não perder oportunidades de transição (D-011).
  - As restantes vagas ficam fora da shortlist, mas a análise continua na base de dados.
  - A shortlist tem no máximo 20 vagas, e só entram vagas vistas nas fontes nos últimos 30 dias.
- **O LLM escreve a explicação** de cada recomendação: porquê, se vale a pena candidatar-se (sim, talvez ou não) e o próximo passo.
  - É uma única chamada para a shortlist inteira, para poupar o limite.
  - O LLM **não altera a ordem**. Se a chamada falhar, a shortlist é gravada na mesma, sem explicações.
- **Resultado:**
  - tabela `shortlist`, ligada à última execução; correr o A5 outra vez substitui a shortlist;
  - relatório em Markdown em `data/reports/shortlist_<data>_run<N>.md`, fora do Git;
  - comando: `python -m agents.a5_matchmaker.run`, ou com `--no-explain` para não usar o LLM.

### 4.6. A6 — Interview Preparation
- Ativado pela app quando escolhes uma vaga. Usa os relatórios do A2 e do A3 já guardados. **Não tem acesso à web**, porque recebe o perfil do utilizador (D-012).
- **Entrevista simulada:** conversa com várias trocas na app (6 perguntas, uma de cada vez, com avaliação, dificuldade crescente e avaliação final). A conversa fica guardada na base de dados.

---

## 5. Dados

### 5.1. Comunicação entre agentes

Os agentes **não comunicam diretamente entre si**. Cada agente lê o que precisa da base de dados e escreve lá o seu resultado. O orchestrator só passa o identificador da execução (`run_id`).

```
A1 ──escreve──> jobs ──lê──> A3 ──escreve──> job_analyses ──lê──> A5
```

Vantagens: cada agente pode ser testado e executado sozinho; se um falhar, os dados dos outros não se perdem; e há sempre histórico.

O **formato** de cada resultado é definido uma única vez, como modelo Pydantic, em `agents/common/models.py`. É esse mesmo modelo que valida a resposta do LLM e que é gravado na base de dados.

### 5.2. Tabelas (primeira versão)

| Tabela | Conteúdo | Escrita por |
|---|---|---|
| `runs` | Cada execução do pipeline: data, estado, erros, custo em tokens | Orchestrator |
| `jobs` | Uma linha por vaga única (identificador, empresa, título, local, regime, texto, primeira pontuação, estado) | A1 |
| `job_sources` | Onde cada vaga foi encontrada (fonte, link, data de publicação, data da última confirmação) | A1 |
| `companies` | Uma linha por empresa | A1 / A2 |
| `company_reports` | Relatórios do A2, com data | A2 |
| `job_analyses` | Análises do A3 (JSON + pontuação) | A3 |
| `market_reports` | Relatórios do A4 (modo, período, amostra) | A4 |
| `shortlist` | Ranking semanal, **categoria da oportunidade** A/B/C (`opportunity_category` no código) e justificação | A5 |
| `applications` | Acompanhamento das candidaturas (estado, datas, notas) | App (tu) |
| `interviews` | Entrevistas reais e simuladas, com o feedback dos recrutadores | App / A6 |

### 5.3. Ficheiros

```
agents/
  common/            Código partilhado: base de dados, cliente do LLM, leitura do perfil, modelos Pydantic
  orchestrator/      run_weekly.py
  a1_job_finder/     sources/ (um adaptador por fonte), dedup, prefilter
  a2_ … a6_ …        Um módulo por agente, com os seus prompts
app/                 streamlit_app.py
config/              Pesos do A5, lista de empresas-alvo, lista de consultoras (vai para o Git)
data/                career.db, reports/ (fora do Git)
logs/                Um ficheiro por execução (fora do Git)
tests/               Testes com pytest
.env                 Chaves reais (fora do Git) — ANTHROPIC_API_KEY, ITJOBS_API_KEY
```

---

## 6. Segurança e privacidade

- As chaves de API ficam só no `.env` (nunca no Git); o `.env.example` lista-as sem valores.
- `data/` e `logs/` ficam fora do Git: contêm as tuas candidaturas e análises.
- O MASTER_PROFILE é enviado à API da Anthropic em cada análise. É necessário para o sistema funcionar; convém saberes que isto acontece.
- Os textos que vêm de anúncios e páginas web são tratados como **dados, nunca como instruções** para o LLM (proteção contra anúncios com texto malicioso).

---

## 7. Custos (estimativa a confirmar na Fase 5)

📐 **Estimativa grosseira**, com base nos preços atuais do `claude-opus-5-5` (4 $ por milhão de tokens de entrada e 20 $ por milhão de tokens de saída; a leitura da cache custa 0,20 $ por milhão):

| Agente | Pressuposto | Ordem de grandeza por semana |
|---|---|---|
| A1 | Sem LLM | 0 $ |
| A3 | ~50 vagas, com cache e Batch | ~2–4 $ |
| A2 | ~15 empresas novas, com pesquisa web | ~3–8 $ |
| A4 | 1 relatório | <1 $ |
| A5 | Justificações das ~20 vagas do topo | ~1 $ |
| **Total semanal** | | **~6–14 $** (≈ 25–60 $ por mês) |

O A6 depende de quanto o usares (estimativa: 0,50–2 $ por preparação completa com entrevista simulada).

**Formas de baixar o custo, se quiseres** (decisão tua, não minha):
- Usar um modelo mais barato (Claude Sonnet 5.5 ou Haiku 5.5) nas tarefas mais simples, como o A3 ou as justificações do A5, e medir se a qualidade se mantém.
- Subir o limite do pré-filtro do A1 (menos vagas para o A3).
- Analisar as empresas com menos frequência.

O custo real de cada execução fica registado na tabela `runs`, para ser comparado com esta estimativa.

---

## 8. Ordem de implementação (Fase 5)

O objetivo é ter um **sistema mínimo a funcionar de ponta a ponta** e completá-lo depois.

| Passo | O quê | Aprendes |
|---|---|---|
| 0 | Instalar o Python, criar o ambiente virtual e as dependências; criar a base de dados | Python, pip, SQL básico |
| 1 | **A1** com ITJobs + Greenhouse/Lever/Ashby + uma fonte remota; duplicados; pré-filtro | Pedidos HTTP, JSON, testes |
| 2 | **A3** | API da Anthropic, structured outputs, cache |
| 3 | **A5** simples (ranking + relatório em Markdown) | Lógica de pontuação |
| 4 | **Orchestrator** + atalho de arranque | ⇒ **MVP: um comando gera a shortlist da semana** |
| 5 | **A2** | Ferramentas de pesquisa web |
| 6 | **A4** | pandas, estatística descritiva |
| 7 | **App** Streamlit (shortlist, candidaturas, importação manual) | Interfaces |
| 8 | **A6** | Conversas com várias trocas |

---

## 9. Validação (respostas do utilizador, 23/11/2026)

| Pergunta | Decisão |
|---|---|
| 1. Orçamento | O utilizador não quer ultrapassar o limite da subscrição Claude Pro. **Em aberto:** a subscrição Pro não inclui o uso da API (ver secção 10) |
| 2. Nomes | **Aceite.** As funções passam a **Nível 1–4** (`role_tier`) e as oportunidades mantêm as **Categorias A/B/C** (`opportunity_category`) |
| 3. Agendamento | **Arranque manual** pelo utilizador, em vez de automático (D-008 revista) |
| 4. LinkedIn | **Sem automação** (D-005) |

## 10. Como pagar o uso do LLM — decidido: opção B (D-009)

> ✅ **Decisão de 2026-11-23:** opção B. Os agentes usam o Claude Code (`claude -p`) com a subscrição Pro. Ver D-009 em `DECISIONS.md`.

A subscrição **Claude Pro** cobre o claude.ai e o Claude Code. **Não inclui chamadas à API da Anthropic**, que são pagas à parte, na Claude Console, com créditos pré-pagos. Há duas opções:

| | **Opção A — API com créditos pré-pagos** | **Opção B — Claude Code em modo não interativo (usa a subscrição Pro)** |
|---|---|---|
| Custo extra | Sim. Com créditos pré-pagos e um limite mensal definido na Console, nunca se gasta mais do que o limite | Nenhum |
| Limites | Os que definires | Os da subscrição Pro, **partilhados** com o uso normal do Claude e do Claude Code (incluindo o tempo em que estamos a construir o projeto) |
| Aprendizagem | Uso direto da API, que é uma lacuna do perfil e um ponto forte para o portfólio | Menor: o Claude Code faz a ponte |
| Funcionalidades | Structured outputs, cache e Batch API (−50%) | Menos controlo sobre o formato e o custo de cada chamada |
| Alterações à arquitetura | Nenhuma | D-003 é revista: os agentes chamam o comando `claude` em vez da API |

