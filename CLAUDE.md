# CLAUDE.md

Instruções para o Claude Code neste repositório.

## Resumo do projeto

O **Career Intelligence System** é um sistema multiagente pessoal de apoio à carreira. Cruza o perfil profissional do utilizador (MASTER PROFESSIONAL PROFILE) com o mercado de trabalho tecnológico para encontrar, analisar e classificar oportunidades de emprego e preparar entrevistas.

- Descrição completa: `docs/PROJECT_BRIEF.md`
- Arquitetura e pipeline: `docs/ARCHITECTURE.md`
- Decisões: `docs/DECISIONS.md`
- Progresso: `docs/PROGRESS.md`

O projeto avança por fases (ver `PROJECT_BRIEF.md`). Não implementar agentes antes de o MASTER PROFILE estar validado pelo utilizador.

## Estrutura de pastas

```
docs/            Documentação (brief, arquitetura, decisões, progresso)
profile/         MASTER_PROFILE.md (referência de todos os agentes)
  raw/           CV e documentos originais (privado, fora do Git)
agents/
  orchestrator/  Coordenador do pipeline (código determinístico, não é um LLM)
  a1_job_finder/ a2_company_intel/ a3_job_intel/
  a4_market_intel/ a5_matchmaker/ a6_interview_prep/
app/             App local (a desenvolver mais tarde)
data/            Base de dados local (fora do Git)
logs/            Logs de execução (fora do Git)
```

## Regras

1. **Idioma:** código, nomes de ficheiros, variáveis, funções e classes em **inglês**. Documentação (`.md`, README, explicações) em **português de Portugal**.
2. **Segredos:** nunca fazer commit de segredos (`.env`, chaves de API, tokens, palavras-passe). Novas variáveis vão para o `.env.example`, sempre sem valores reais.
3. **Dados pessoais:** nunca fazer commit do conteúdo de `profile/raw/`, `data/` ou `logs/`.
4. **Nunca inventar dados** sobre vagas, empresas ou salários (nem tecnologias, número de colaboradores, etc.). O que não for conhecido é assinalado como **desconhecido**. Separar sempre factos, estimativas e opiniões.
5. **Orchestrator determinístico:** o orchestrator não usa LLM (ver D-001 em `docs/DECISIONS.md`).
6. **Decisões:** registar as decisões técnicas importantes em `docs/DECISIONS.md`.
7. **Utilizador principiante** em Python e Git (nível 1/5): explicar sempre o que se faz e porquê, em linguagem simples.
8. **Commits:** não fazer commits nem push; o utilizador fá-los manualmente, salvo pedido explícito.
9. **No fim de cada sessão de trabalho, atualizar `docs/PROGRESS.md`** (entrada nova no topo, com data, o que foi feito e o próximo passo).
