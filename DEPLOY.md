# Deployment Guide — Ayuvora

Ayuvora is a two-part project: a **FastAPI backend** (Python) and a **Vite + React frontend** (Node). Both can be deployed for free on Render, which also gives you automatic deploys on every `git push`.

## Prerequisites

- Python 3.11+
- Node.js 20+
- A GitHub repository connected to Render

## Option 1: Render (recommended — free, auto-deploys on push)

1. Push this project to GitHub.
2. Log in to [Render](https://render.com) and create a **Blueprint** using `render.yaml` at the repo root, or create two web services manually:
   - **Backend**: root dir `backend/`, build `pip install -r requirements.txt`, start `uvicorn main:app --host 0.0.0.0 --port $PORT`
   - **Frontend**: root dir `frontend/`, build `npm install && npm run build`, start `npm run preview -- --host 0.0.0.0 --port $PORT`
3. Set the frontend env var `VITE_API_URL` to your backend's Render URL (e.g. `https://ayuvora-backend.onrender.com`).
4. Set the backend env var `CORS_ORIGINS` to your frontend's Render URL so the browser allows cross-origin requests.

Every subsequent `git push` to `main` triggers a rebuild and redeploy of both services automatically.

## Option 2: Railway (free tier, auto-deploys on push)

1. Connect your GitHub repo to [Railway](https://railway.app).
2. Add two services: one for `backend/` and one for `frontend/`.
3. Set the same env vars as above.
4. Railway redeploys automatically on every push to the connected branch.

## Local development

```powershell
# Backend (terminal 1)
cd backend
python -m pip install -r requirements.txt
uvicorn main:app --reload --port 8000

# Frontend (terminal 2)
cd frontend
npm install
npm run dev
```

The frontend proxies `/api` to `http://localhost:8000` during development.

## Environment variables

| Service | Variable | Example |
|---------|----------|---------|
| Backend | `CORS_ORIGINS` | `https://your-frontend.onrender.com,http://localhost:5173` |
| Backend | `AYUVORA_MAX_FILE_BYTES` | `10485760` |
| Frontend | `VITE_API_URL` | `https://your-backend.onrender.com` |

## Notes

- The backend accepts six CSV uploads per analysis and runs the data-prep, risk-scoring, and forecasting scripts.
- All data is simulated/demonstration data — not real patient data.
- See `README.md` for project overview and `PROJECT_EXPLANATION.md` for technical details.
