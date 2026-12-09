# app/

App local em **Streamlit** (D-007). Lê e escreve a mesma base de dados dos agentes (`data/career.db`).

**Abrir:** duplo clique em `run_app.bat`, na pasta do projeto. A app abre no browser em http://localhost:8501. Mantém a janela preta aberta enquanto usas a app; para a fechares, fecha essa janela.

| Página | Para quê |
|---|---|
| Shortlist | A shortlist de cada execução: categoria, pontuação, "vale a pena?", próximo passo, análise completa do A3 e marcação da candidatura |
| Vagas | Todas as vagas, com filtros (estado, nível, texto). Clica numa linha para ver os detalhes, incluindo os motivos da triagem |
| Candidaturas | Acompanhar as candidaturas: interessado, candidatei-me, em entrevistas, proposta, rejeitado ou desisti |
| Entrevistas | Para cada candidatura: preparação, entrevista simulada e relatório da empresa |
| Mercado | Áreas, tecnologias e salários nas vagas recolhidas, e pesquisa de um tema na web |
| Importar vaga | Juntar uma vaga que encontraste sozinho (por exemplo, no LinkedIn). Vai sempre para o A3, à frente das outras |
| Execuções | Histórico das execuções e botão **Correr pesquisa agora** (A1 → A3 → A2 → A4 → A5) |

Ficheiros:
- `streamlit_app.py`: as páginas;
- `ui.py` e `style.css`: o aspeto (cartões, títulos, mensagens);
- `static/`: a letra Inter, gratuita (licença em `InterLICENSE.txt`);
- `../.streamlit/config.toml`: as cores, em modo claro e escuro;
- `data.py`: as leituras e escritas na base de dados (testadas em `tests/test_app_data.py`).
