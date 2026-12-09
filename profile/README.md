# profile/

O teu perfil profissional: é a referência de todos os agentes. Faz isto **antes** de correr os agentes.

1. Copia o modelo: `Copy-Item profile\MASTER_PROFILE.template.md profile\MASTER_PROFILE.md`
2. Abre o Claude (no claude.ai ou no Claude Code) e cola este pedido:

   > Age como um consultor de carreira sénior especializado no mercado tecnológico. Não assumas que conheces as minhas competências nem a minha senioridade.
   > Entrevista-me, uma pergunta de cada vez, sobre o que eu fazia realmente no dia a dia, para além do CV. Questiona as respostas vagas.
   > Classifica cada competência como comprovada, formação, conhecimento teórico, contacto pontual ou a desenvolver.
   > No fim, preenche o modelo `MASTER_PROFILE.template.md` comigo. Confirma comigo antes de o dares como final.

3. Junta o teu CV e o teu LinkedIn quando ele os pedir. Não incluas informação confidencial das empresas onde trabalhaste.
4. Revê o resultado com calma e guarda-o em `profile/MASTER_PROFILE.md`.
5. Passa as funções (secção 8) para `config/prefilter.toml` e o salário (secção 13) para `config/ranking.toml`.

O `MASTER_PROFILE.md` e a pasta `raw/` (CV e outros documentos) **nunca vão para o Git**: o `.gitignore` já os exclui.

O brief completo do projeto, com as instruções originais da entrevista, está em `docs/PROJECT_BRIEF.md` (secção 2).
