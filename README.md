# DarkShield

DarkShield detects common dark-pattern phrases on shopping pages and screenshots. It includes guest-only scanning, private browser-based scan history, PDF reports, an awareness quiz, a buyer checklist, a public contact form and a separate administrator console.

## Project layout

- `backend/`: FastAPI API, MongoDB persistence, detector and PDF generation.
- `frontend/`: React application built with CRACO / Create React App.

> The supplied repository uses React JavaScript + CRACO (not Vite + TypeScript). The existing framework and visual design have been preserved.

## Backend setup

1. Create a MongoDB Atlas database and allow your backend host IP/network in Atlas Network Access.
2. Copy `backend/.env.example` to `backend/.env` and fill in the values.
3. Use Python 3.11 or 3.12 for broad package compatibility.
4. Install and start:

```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn server:app --reload --host 0.0.0.0 --port 8000
```

Required backend environment variables:

- `MONGO_URL`: MongoDB connection string.
- `DB_NAME`: database name.
- `JWT_SECRET`: random secret with at least 32 characters.
- `ADMIN_EMAIL`: the single admin account email, created on first startup.
- `ADMIN_PASSWORD`: initial admin password; bcrypt hashes it before storage (maximum 72 UTF-8 bytes).
- `CORS_ORIGINS`: comma-separated allowed frontend origins.

On startup the API creates MongoDB indexes, seeds the six existing detection categories and their phrases without overwriting existing edits, and seeds quiz/checklist content if those collections are empty. The first admin is created only if the configured email does not already exist. To rotate the admin password after the first seed, update the admin record through a controlled database operation or implement a password-rotation workflow; changing `ADMIN_PASSWORD` alone does not overwrite an existing hash.

## Frontend setup

```bash
cd frontend
npm ci
```

Copy `frontend/.env.example` to `frontend/.env` and set `REACT_APP_BACKEND_URL` to the backend URL, without a trailing slash. Then:

```bash
npm start
```

For production:

```bash
npm run build
```

The frontend uses the `X-Client-Id` header on API requests. A random UUID is generated in the browser and stored in localStorage. It is an anonymous browser identifier, not a verified identity; clearing browser storage or using another browser creates a separate history. The server scopes scan list, detail, delete and PDF endpoints to the supplied client ID. Do not treat this mechanism as authentication against a malicious user who deliberately copies another browser's identifier.

## Admin console

- Open `/admin/login` on the frontend.
- Sign in using `ADMIN_EMAIL` and `ADMIN_PASSWORD` configured on the backend.
- The API issues an eight-hour JWT. Protected admin endpoints require `Authorization: Bearer <token>`.
- Admin API endpoints are under `/api/admin`; all except the login endpoint require the admin JWT.
- The admin console includes dashboard statistics, all scans, detection rules, quiz items, checklist items and contact messages.

## Public contact form

The public `/contact` page collects a required name, valid email and message (maximum 1,000 characters), with an optional subject. A honeypot and per-IP hourly submission limit provide basic spam resistance. Contact details are stored only with the contact message and are not attached to scan records. The form displays: “Your name and email are used only to reply to you.”

## Deployment

### Render (backend)

- Set the service root directory to `backend` (or use the repository root with the corresponding build/start commands). The included `backend/.python-version` selects Python 3.12.7.
- Build command: `pip install -r requirements-render.txt`
- Start command: `uvicorn server:app --host 0.0.0.0 --port $PORT`
- Add `MONGO_URL`, `DB_NAME`, `JWT_SECRET`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`, and `CORS_ORIGINS` as Render environment variables.

### Vercel (frontend)

- Set the project root directory to `frontend`.
- Build command: `npm run build`
- Output directory: `build`
- Set `REACT_APP_BACKEND_URL` to the Render service URL and redeploy.
- Keep `frontend/vercel.json` so client-side React routes resolve to `index.html`.

## API notes

- Guest scan endpoints require `X-Client-Id`.
- Guest history, scan details, deletion and PDF access are scoped to that client ID.
- Admin dashboard and management endpoints are protected by the shared admin dependency.
- Never commit `.env`, credentials or production secrets.

## Tests

Backend unit tests are in `backend/tests`. Install `requirements-dev.txt` and run the local admin-auth tests:

```bash
cd backend
pip install -r requirements-dev.txt
pytest -q tests/test_admin_auth.py
```

The `test_darkshield_api.py` suite is an integration suite that requires a running deployed API URL in `REACT_APP_BACKEND_URL`; it exercises live URL scans and should be run only when that API is available.
