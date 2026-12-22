# OnMyWay

The calendar that gets you there on time.

## Getting started

You need Git and Node.js (LTS). On Windows:

```powershell
git clone https://github.com/onereborn/on-my-way.git
cd on-my-way
npm.cmd install
npm.cmd run dev
```

Then open http://localhost:3000. The home page is in `app/page.tsx`.

## Python backend

You need Python 3.12. Run this once:

```powershell
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

Then start it in a second terminal, next to the website:

```powershell
backend\.venv\Scripts\python.exe -m uvicorn main:app --app-dir backend --reload --reload-dir backend --port 8000
```

Try your endpoints at http://localhost:8000/docs.

Keep API keys in `.env.local`, which Git ignores. Never commit them.
