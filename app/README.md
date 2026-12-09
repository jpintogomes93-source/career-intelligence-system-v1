# app/

Local app built with **Streamlit** (D-007). It reads and writes the same database as the agents (`data/career.db`).

**Open it:** double-click `run_app.bat` in the project folder. The app opens in the browser at http://localhost:8501. Keep the black window open while you use the app; to close the app, close that window.

| Page | What for |
|---|---|
| Shortlist | The shortlist of each run: category, score, "worth applying?", next step, A3's full analysis and the application status |
| Jobs | Every job, with filters (status, level, text). Click a row to see the details, including the pre-filter notes |
| Applications | Track your applications: interested, applied, interviewing, offer, rejected or withdrew |
| Interviews | For each application: preparation, mock interview and the company report |
| Market | Areas, technologies and salaries in the jobs collected, and web research on a topic |
| Import job | Add a job you found yourself (for example, on LinkedIn). It always goes to A3, ahead of the others |
| Runs | History of the runs and the **Run search now** button (A1 → A3 → A2 → A4 → A5) |

Files:
- `streamlit_app.py`: the pages;
- `ui.py` and `style.css`: the look (cards, headings, messages);
- `static/`: the free Inter font (licence in `InterLICENSE.txt`);
- `../.streamlit/config.toml`: the colours, in light and dark mode;
- `data.py`: reads and writes to the database (tested in `tests/test_app_data.py`).
