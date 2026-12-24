# Admin Dashboard

React, TypeScript, Vite, and Tailwind CSS dashboard for authorized reviewers to inspect fictional submissions, masked sensitive fields (`survey_number`), review flags, audit timelines, and print/export demonstration summaries via the FastAPI backend.

## Development on Windows

```powershell
cd apps\admin
npm.cmd install
npm.cmd run dev
```

Run tests and production build:

```powershell
npm.cmd test
npm.cmd run build
```

Configure `VITE_API_BASE_URL` in `.env.local` (default: `http://localhost:8000`).
