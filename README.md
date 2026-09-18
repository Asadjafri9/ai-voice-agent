# HVAC AI Voice Receptionist

An AI voice receptionist for a single HVAC business: a caller phones the Vapi
number, the assistant qualifies the request and books a real appointment, and
the call, transcript, summary, and appointment appear in the admin dashboard
within seconds.

## Demo

Video walkthrough: https://youtu.be/C-Yv8FLzbME

## Stack

- **Frontend:** Next.js 15 (App Router), TypeScript strict, Tailwind CSS,
  shadcn-style components, Lucide icons, Recharts
- **Backend:** FastAPI, Pydantic v2, async PyMongo (`AsyncMongoClient`), httpx
- **Database:** MongoDB Atlas (replica set — booking runs in transactions)
- **Voice:** Vapi (telephony, transcription, model, tools, structured output)
- **Hosting:** Vercel (frontend), Railway always-on service (backend)

## Repository layout

```
frontend/    Next.js app — app/, components/, hooks/, lib/, types/
backend/     FastAPI app — app/{api,auth,core,db,integrations,models,
             repositories,schemas,services}, scripts/, tests/
plan/        MVP implementation plan
docs/        Feature ledger, decisions, release checklist, Vapi config export
.github/     CI workflow
```

## Run locally

1. Copy `backend/.env.example` to `backend/.env` and fill in `MONGODB_URI`,
   `DEMO_ADMIN_PASSWORD`, `VAPI_API_KEY`, and `VAPI_HMAC_SECRET`. Copy
   `frontend/.env.example` to `frontend/.env.local`.

2. Backend:

   ```bash
   cd backend
   python3 -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt -r requirements-dev.txt
   python -m scripts.seed
   uvicorn app.main:app --reload --port 8000
   ```

3. Frontend (separate terminal):

   ```bash
   cd frontend
   npm install
   npm run dev
   ```

4. Open http://localhost:3000 and sign in with `DEMO_ADMIN_EMAIL` /
   `DEMO_ADMIN_PASSWORD` from `backend/.env`.

Browser requests go to `/api/v1/*` on the frontend origin; `next.config.ts`
rewrites them to `BACKEND_URL` server-side, so the HTTP-only session cookie
works across Vercel and Railway without cross-site cookie issues.

## Scripts (backend/)

| Command | Purpose |
|---|---|
| `python -m scripts.seed` | Idempotent seed: CoolAir business, services, ZIPs, slots, admin |
| `python -m scripts.reset_demo --confirm` | Delete demo calls/customers/appointments, restore slot counts |
| `python -m scripts.vapi_setup --server-url <url>` | Provision Vapi credential, tools, assistant, structured output, phone number |

## Backend deploy (Railway)

The backend deploys to Railway from `backend/` (Nixpacks, pinned by
`backend/railway.toml` and `backend/.python-version`):

1. Railway → New Project → Deploy from GitHub repo → `ai-voice-agent`.
2. Service settings → Root Directory: `backend`.
3. Variables → Raw Editor → paste `backend/.env.railway` (gitignored; contains
   production values) and set `API_BASE_URL` to the generated domain.
4. Deploy → copy the public domain, then set Vercel `BACKEND_URL` to it and
   redeploy the frontend (`vercel env` + `vercel deploy --prod`).
| `python -m scripts.smoke_test --base-url <url> --email <e> --password <p> [--hmac-secret <s>]` | Production smoke suite |

## Testing

```bash
cd backend
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest tests -q
```

Integration tests run against the Atlas test database (`MONGODB_DATABASE=ai_voice_agent_test`)
and are skipped automatically when `MONGODB_URI` is unset.

## API overview

Public: `GET /api/v1/health/live`, `GET /api/v1/health/ready`,
`POST /api/v1/integrations/vapi/server` (HMAC-authenticated).

Admin (session cookie): `/auth/*`, `/business`, `/services`, `/availability`,
`/customers`, `/appointments`, `/calls`, `/dashboard/summary`, `/dashboard/activity`.

All admin data is scoped to the session admin's `business_id`; Vapi requests
resolve the tenant from trusted call metadata (phone-number ID, then assistant
ID), never from model arguments.
