# ResultPro AI — Student Result Management System

A local, portfolio-ready student examination and result management prototype. It uses Python/FastAPI, SQLite and a responsive HTML/CSS/JavaScript frontend; no Node.js, separate database server, external AI API, or internet connection after Python dependencies are installed.

## Windows quick start (PowerShell)

Extract the ZIP, open PowerShell inside the **ResultPro_AI** folder and run:

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

Open http://127.0.0.1:8769 in your browser. Ctrl+C stops the server.

Manual setup if preferred:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8769
```

Linux/macOS: `sh start.sh`.

A Python interpreter (3.10+, tested here on 3.12) is required. Installation needs access to the Python package index. Windows commands are provided but were not executed in this Linux environment.

## Demo accounts

| Role | Username | Password |
|---|---|---|
| Administrator | admin | Admin@123 |
| Teacher | teacher | Teacher@123 |
| Student | student | Student@123 |

The first run creates a demo database with 10 fictional students, two classes, six subjects, four examinations and sample marks. Use the demo buttons on the login screen to fill the credentials. All data is stored locally in `data/resultpro.db`. New student usernames are their lowercased roll numbers, while a later roll edit preserves the login username. Every demo student uses Student@123 initially. Only use these known credentials for local demonstration.

## Functional modules

- **Admin:** create and edit students, teachers, classes, subjects and exams; enter marks, publish or unpublish results; view dashboards, detailed results, PDF report cards and Excel exports.
- **Teacher:** view assigned class and subject, enter marks for the assigned subject only, view and export subject results.
- **Student:** view only their own published examination records, subject grades, latest GPA, performance trends and PDF report cards.
- **Result integrity:** scores must be 0–100. Publication requires all marks in the class roster. Published results are locked; students added later do not change old published results. Unpublishing hides the exam and permits edits.
- **Account:** hashed passwords (PBKDF2-SHA256 with random salt), expiring server-side sessions, HttpOnly SameSite cookies, role checks, password change and logout.
- **Insights:** identifies low subject marks (below 60%) and high-priority cases (any failed subject), displays past exam averages and provides rule-based academic support suggestions.

## Grading policy (demonstration)

All subjects are marked out of 100. Overall percentage is the unweighted average of subject scores. GPA is credit-weighted:

GPA = sum(subject grade points × credit hours) / sum(credit hours)

| Marks | Grade | Grade points |
|---|---|---:|
| 90–100 | A+ | 4.0 |
| 85–<90 | A | 4.0 |
| 80–<85 | A− | 3.7 |
| 75–<80 | B+ | 3.3 |
| 70–<75 | B | 3.0 |
| 65–<70 | B− | 2.7 |
| 60–<65 | C+ | 2.3 |
| 55–<60 | C | 2.0 |
| 50–<55 | D | 1.0 |
| Below 50 | F | 0.0 |

A pass requires every subject to achieve 50 or above. Incomplete exams do not receive a GPA. Rankings are based on percentage within the exam scope, with equal marks sharing a rank. The teacher's rank is within the assigned subject. The dashboard shows the latest published exam in the user's authorized scope; its trend compares exams within that exam's class. This is an illustrative exam-level grading policy, not an official institution-approved semester GPA/CGPA policy.

## Recommended demonstration

1. Login as admin and view the dashboard.
2. Open Examinations and select the class B draft final examination.
3. Review/modify marks and save, then publish the exam.
4. Export the class results to Excel and a student report card to PDF.
5. Login as teacher to inspect assigned-subject results.
6. Login as student to view personal published records and download a PDF.
7. Open Performance insights and examine the reasons for the academic support flags.
8. For a fresh class, create class → subjects → students → teachers → exam → marks → publish.

## Tests

Install test dependencies and run the isolated API integration suite:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

This suite uses a temporary database, not the real application database. A browser smoke test is also included in tests/browser_check.py. For a fresh **throwaway demo instance** only, install Playwright and its Chromium browser, run a local server on port 8769, then execute the script. The browser test creates sample data and changes sample marks, so never execute it against a real school database.

```powershell
.\.venv\Scripts\python.exe -m pip install playwright
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe tests\browser_check.py
```

## Project structure

- app.py: API routes, schema, grading, authorization, reporting
- static/: responsive frontend
- data/: automatically created local database
- tests/: API integration and optional browser checks
- start.ps1 / start.sh: startup scripts
- requirements.txt: runtime dependencies

## Limitations and next steps

This is a local demonstration prototype, not production-ready student information software. The insights are transparent rules, not trained AI predictions or a chatbot. Institution-specific CGPA/semester weighting, configurable grading policy, import workflows, record archival/deletion, password reset, detailed audit trails, and multi-institution administration are future enhancements. Before using real student records, change every demo password, remove demo data and add deployment security (HTTPS, rate limiting, backups, access auditing, secure cookie configuration, and institutional privacy review). Keep the service bound to localhost by default.
