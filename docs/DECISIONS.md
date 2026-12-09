# Registo de decisões

Cada decisão técnica importante fica registada aqui, para mais tarde se perceber **o que** se decidiu e **porquê**.

Formato de cada entrada: número, data, contexto, decisão, motivo e consequências. As entradas novas vão para o fim do ficheiro.

---

## D-001 — Orchestrator determinístico em vez de agente LLM

- **Data:** 2026-11-16
- **Estado:** Aceite

**Contexto**
O sistema precisa de um componente que arranque o pipeline todas as segundas-feiras e coordene os agentes: A1 → (A2, A3, A4 em paralelo) → A5. Esse coordenador podia ser um agente LLM, que decide em cada momento o que fazer, ou código normal com uma sequência fixa.

**Decisão**
O orchestrator é **código determinístico**, ou seja, um programa que faz sempre os mesmos passos pela mesma ordem. Não é um LLM.

**Motivo**
- A ordem do pipeline é fixa e conhecida à partida. Não há nenhuma decisão a tomar que precise de "raciocínio".
- Com as mesmas entradas, faz sempre o mesmo. Isto torna o sistema previsível e reprodutível.
- É mais fácil de testar e de depurar: quando algo falha, sabe-se exatamente em que passo.
- Não gasta tokens nem dinheiro em API só para coordenar.
- Elimina o risco de alucinação no controlo do fluxo, por exemplo saltar um agente ou correr pela ordem errada.
- O LLM fica reservado para onde acrescenta valor: dentro dos agentes (análise de vagas, empresas, mercado, entrevistas).

**Consequências**
- Para alterar o fluxo é preciso alterar o código do orchestrator. O fluxo não se adapta sozinho.
- Os erros de cada agente têm de ser tratados explicitamente no código (tentar de novo, saltar, registar em `logs/`).

---

## D-002 — MASTER_PROFILE.md versionado no repositório privado

- **Data:** 2026-11-17
- **Estado:** Aceite

**Contexto**
O `profile/MASTER_PROFILE.md` (v1.0, validado pelo utilizador na Fase 2) contém dados pessoais e salariais. A regra geral do projeto é não pôr dados pessoais no Git: `profile/raw/`, `data/` e `logs/` estão excluídos no `.gitignore`. Era preciso decidir se o MASTER_PROFILE segue a mesma regra ou se fica versionado.

**Decisão**
O `profile/MASTER_PROFILE.md` **fica versionado** no repositório (ou seja, guardado no Git, com histórico de alterações). Isto só é aceitável porque o repositório é **privado**.

**Motivo**
- É a referência principal de todos os agentes. Faz parte do "código-fonte" do sistema, não é um dado gerado.
- Vai evoluir (novas versões, correções). Com o Git fica o histórico de cada alteração e é possível voltar a uma versão anterior.
- Fica com cópia de segurança no repositório remoto e disponível noutro computador.
- Os documentos originais (`profile/raw/`) continuam fora do Git: o perfil é um resumo validado, não os ficheiros brutos.

**Consequências**
- O repositório tem de continuar **privado**. Se algum dia passar a público, é obrigatório antes retirar o MASTER_PROFILE do Git **e do histórico** (não basta apagar o ficheiro, porque as versões antigas ficam guardadas nos commits anteriores).
- Não partilhar o repositório nem dar acesso a terceiros sem ter isto em conta.
- O `.gitignore` não é alterado: o ficheiro entra no Git por decisão explícita.

---

## D-003 — Python + API da Anthropic direta, sem frameworks de agentes

- **Data:** 2026-11-23
- **Estado:** Aceite em parte (23/11/2026): Python e sem frameworks de agentes. **A forma de aceder ao LLM foi substituída pela D-009** (Claude Code com a subscrição Pro, em vez da API direta)

**Contexto:** era preciso escolher a linguagem e a forma de usar o LLM. As alternativas eram: API direta, frameworks de agentes (LangChain, CrewAI) ou Managed Agents da Anthropic (agentes alojados pela Anthropic).

**Decisão:** Python 3.12+ e a biblioteca oficial `anthropic` (Messages API), com structured outputs validados por Pydantic. Modelo por omissão: `claude-opus-5-5`.

**Motivo:** o fluxo é fixo (D-001) e cada agente faz uma tarefa delimitada, por isso não precisa de um agente autónomo. A API direta é a mais fácil de perceber para um principiante e fecha diretamente uma lacuna do perfil. Os Managed Agents cobram também o tempo de sessão e escondem a parte que se quer aprender.

**Consequências:** somos nós a escrever o código de cada chamada e o tratamento de erros. Se mais tarde um agente precisar de muitos passos autónomos, reavaliar.

---

## D-004 — SQLite como base de dados

- **Data:** 2026-11-23
- **Estado:** Aceite (23/11/2026)

**Decisão:** uma base de dados SQLite num único ficheiro (`data/career.db`), fora do Git.

**Motivo:** não precisa de servidor nem de instalação (vem com o Python), chega para um utilizador e milhares de vagas, e serve para praticar SQL (lacuna do perfil).

**Consequências:** sem acesso simultâneo de vários computadores. Cópias de segurança manuais do ficheiro. Se um dia for preciso, a migração para PostgreSQL é simples.

---

## D-005 — Só fontes de vagas com acesso oficial ou público; LinkedIn, Indeed e Glassdoor só por importação manual

- **Data:** 2026-11-23
- **Estado:** Aceite para a V1 (23/11/2026)

**Decisão:** o A1 usa a API do ITJobs (com chave), as APIs públicas de *job boards* Greenhouse/Lever/Ashby, e as APIs públicas de vagas remotas (Himalayas, RemoteOK, Remotive). O LinkedIn, o Indeed e o Glassdoor entram por importação manual (link ou texto colado na app).

**Motivo:** o LinkedIn proíbe a recolha automática nos seus termos de utilização, e isso pode levar ao bloqueio da conta do utilizador, que é essencial para a procura de emprego. O Indeed e o Glassdoor não têm API pública de pesquisa de vagas.

**Consequências:** cobertura automática menor nestes sites. Compensa-se com a lista de empresas-alvo (páginas de carreiras) e com a importação manual.


---

## D-006 — Pontuação e ranking em código; LLM para interpretar e justificar

- **Data:** 2026-11-23
- **Estado:** Aceite (23/11/2026)

**Decisão:** o pré-filtro do A1 e o ranking do A5 são fórmulas em código, com pesos num ficheiro de configuração. O LLM analisa os anúncios (A3) e escreve as justificações (A5), mas não decide a ordem final.

**Motivo:** transparência (sabe-se sempre porque é que uma vaga ficou à frente de outra), custo (as centenas de vagas do A1 não passam pelo LLM) e proteção contra pontuações inflacionadas.

**Consequências:** os pesos têm de ser afinados à mão na Fase 6, com base nos resultados.

---

## D-007 — Streamlit para a app local

- **Data:** 2026-11-23
- **Estado:** Aceite (23/11/2026)

**Decisão:** a app local é feita em Streamlit.

**Motivo:** escreve-se só em Python, sem HTML, CSS nem JavaScript, e corre no próprio computador.

**Consequências:** o aspeto visual é limitado; chega para uso pessoal.

---

## D-008 — Arranque manual do pipeline semanal

- **Data:** 2026-11-23
- **Estado:** Aceite (23/11/2026)

**Contexto:** a proposta inicial era o Agendador de Tarefas do Windows, todas as segundas-feiras. O utilizador preferiu arrancar ele próprio o pipeline.

**Decisão:** o pipeline corre quando o utilizador o arranca: com um comando no terminal ou um atalho `.bat` e, mais tarde, com um botão na app. A app mostra há quantos dias foi a última execução, para servir de lembrete.

**Motivo:** o utilizador controla quando corre e quanto gasta, e não há execuções com o PC ocupado ou sem rede. Os dados continuam só no computador.

**Consequências:** se o utilizador se esquecer, não há pesquisa nessa semana (o lembrete na app reduz este risco). O orchestrator tem de funcionar bem com qualquer intervalo entre execuções (por exemplo, duas semanas seguidas sem correr), pelo que o A1 procura as vagas publicadas desde a **última execução**, e não "na última semana". Juntar o Agendador mais tarde é simples, porque o comando é o mesmo.

---

## D-009 — O LLM é usado através do Claude Code (subscrição Pro), não da API paga

- **Data:** 2026-11-23
- **Estado:** Aceite (23/11/2026). Escolhida pelo utilizador: opção B da secção 10 de `ARCHITECTURE.md`

**Contexto:** a subscrição Claude Pro não inclui a API da Anthropic. As alternativas eram a API com créditos pré-pagos (opção A) e o Claude Code em modo não interativo (opção B).

**Decisão:** os agentes que precisam de LLM (A2, A3, A4, A5 nas justificações e A6) chamam o comando `claude -p` (modo não interativo do Claude Code) a partir do Python. O pedido vai no texto e o resultado é pedido em JSON (`--output-format json`), que depois é validado com Pydantic.

**Motivo:** sem custo extra além da subscrição Pro, que o utilizador já paga.

**Consequências:**
- Os limites de utilização são os da subscrição Pro e são **partilhados** com o uso normal do Claude e com o tempo em que estamos a construir o projeto. O pipeline deve analisar poucas vagas de cada vez (as melhores do pré-filtro) e conseguir continuar no dia seguinte se o limite for atingido.
- Perde-se a Batch API e parte do controlo sobre o formato da resposta. Por isso, cada resposta do LLM é sempre validada no código antes de ser gravada.
- Menos aprendizagem direta da API. Fica uma camada própria (`agents/common/llm.py`) que esconde esta escolha: se um dia se passar para a opção A, só essa camada muda.
- ⚠️ A variável `ANTHROPIC_API_KEY` **não** deve estar definida quando o `claude` é chamado. Se estiver, o Claude Code usa a API, que é paga à parte, em vez da subscrição. A camada `llm.py` retira-a ao chamar o comando.

---

## D-010 — O A1 lê os alertas de vagas do LinkedIn a partir de uma etiqueta do Gmail

- **Data:** 2026-11-24
- **Estado:** Aceite (24/11/2026). Pedido pelo utilizador

**Contexto:** o LinkedIn não tem API e proíbe a recolha automática (D-005), mas o utilizador recebe no Gmail os alertas de vagas do LinkedIn.

**Decisão:** o A1 lê, através da **API oficial do Gmail**, **só os emails com uma etiqueta escolhida pelo utilizador** (`GMAIL_LABEL` no `.env`).
- A única permissão pedida é `gmail.readonly`. O programa não consegue enviar, apagar, mover nem marcar emails como lidos, nem por engano.
- A autorização é dada uma vez no browser e fica em `secrets/`, uma pasta ignorada pelo Git.
- *Alternativa abandonada:* IMAP com palavra-passe de aplicação. A Google não disponibilizou essa opção na conta do utilizador ("não está disponível para a sua conta"), mesmo com a verificação em 2 passos ativa.
- De cada alerta tiram-se o título, a empresa, a localização e o link da vaga.

**Motivo:** o sistema lê o email do próprio utilizador e **não acede ao site do LinkedIn**, por isso continua dentro da D-005.

**Consequências:**
- Os alertas não trazem o texto completo do anúncio, e o sistema **não abre** as páginas do LinkedIn para o obter, porque isso seria recolha automática.
- Estas vagas entram na triagem e na app com os dados do email. Se a mesma vaga já estiver guardada como remota, ou com o mesmo local, os duplicados juntam-se.
- Para o A3 analisar a fundo uma vaga só do LinkedIn, o utilizador abre a vaga na página **Vagas** da app e cola lá o texto do anúncio. Até lá, o A3 não gasta limite com ela.
- O acesso pode ser retirado a qualquer momento em https://myaccount.google.com/permissions.
- É preciso um projeto gratuito no Google Cloud. A app fica em modo **Teste**, com a tua conta como utilizador de teste. Para a pôr "Em produção", a Google exige uma página inicial e uma política de privacidade públicas, o que não compensa numa app pessoal (2026-12-03).
- Em modo Teste, **a autorização expira ao fim de 7 dias**. Renova-se com um duplo clique em `authorize_gmail.bat`. Se expirar, as outras fontes continuam e os alertas em falta são lidos na execução seguinte à renovação.

---

## D-011 — Vagas de transição só entram na shortlist a partir de um mínimo

- **Data:** 2026-12-03
- **Estado:** Aceite (03/12/2026). Correção pedida pelo utilizador

**Contexto:** o brief diz para não eliminar automaticamente as vagas de transição. Na run 3, isso pôs na shortlist vagas inviáveis (uma com compatibilidade 2 em 100). Além disso, 5 das 10 análises foram gastas em vagas "Forward Deployed Engineer", todas com compatibilidade entre 2 e 32.

**Decisão:**
- As vagas de Nível 3 precisam de compatibilidade **≥ 40** para entrar na shortlist (a categoria B exige 50).
- As vagas **"Forward Deployed"** ficam de fora na triagem do A1, porque o perfil só as recomenda "depois de reforçar a programação".

**Consequências:** nenhuma vaga é apagada. Continuam na base de dados e na página **Vagas** da app. Quando a programação estiver reforçada, volta-se a pôr a regra "forward deployed" no Nível 3, em `config/prefilter.toml`.

---

## D-012 — Quem vai à web não vê o perfil; quem vê o perfil não vai à web

- **Data:** 2026-12-04
- **Estado:** Aceite (04/12/2026)

**Contexto:** o A2, o A4 e o A6 precisam de informação da web, e o A6 precisa também do perfil do utilizador (com dados pessoais e salariais). Uma página maliciosa pode conter instruções escondidas para tirar dados ao LLM.

**Decisão:**
- O **A2** e o modo geral do **A4** pesquisam na web, mas **nunca recebem o perfil**, as notas nem as candidaturas. Só podem usar as ferramentas `WebSearch` e `WebFetch`.
- O **A3**, o **A5** e o **A6** usam dados do utilizador, mas **não têm acesso à web**. O A6 lê o relatório da empresa que o A2 já guardou.
- O **A2 corre depois do A3**, e não em paralelo, para só investigar empresas com vagas que valem a pena. Os agentes correm um a seguir ao outro.

**Consequências:** o A6 só conhece a empresa se o A2 já a tiver investigado. Na app há um botão para o fazer. O pipeline demora um pouco mais do que em paralelo, mas gasta menos do limite da subscrição.
