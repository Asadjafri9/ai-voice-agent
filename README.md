# AI Voice Agent

Initial runnable scaffold for the HVAC AI Voice Receptionist MVP. It contains a Next.js demo login screen and a FastAPI API with MongoDB-backed admin authentication. Vapi, appointment booking, and call ingestion are intentionally left as documented placeholders for the next implementation stories.

## Requirements

- Node.js 20+
- Python 3.11+
- MongoDB Atlas cluster and database user

## Run locally

1. Create a MongoDB Atlas database user, allow this computer’s IP address, and copy `backend/.env.example` to `backend/.env`. Set `MONGODB_URI` to the Atlas connection string for the `ai_voice_agent` database. Copy `frontend/.env.example` to `frontend/.env.local` if the API is not on `http://localhost:8000`.
2. Create the backend environment and install dependencies:

   ```bash
   cd backend
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   python -m app.seed
   uvicorn app.main:app --reload --port 8000
   ```

3. In a second terminal, install and run the frontend:

   ```bash
   cd frontend
   npm install
   npm run dev
   ```

Open [http://localhost:3000](http://localhost:3000) and sign in using the `DEMO_ADMIN_EMAIL` and `DEMO_ADMIN_PASSWORD` values in `backend/.env`.

## API placeholders

- `GET /api/v1/health/live` — liveness check
- `GET /api/v1/health/ready` — bounded MongoDB readiness check
- `POST /api/v1/auth/login` — validates the admin in `admin_users`, stores only a hash of a random opaque token in `sessions`, and sets an HTTP-only cookie
- `GET /api/v1/auth/me` — validates the demo session
- `POST /api/v1/auth/logout` — revokes the MongoDB session and clears the cookie
- `GET /api/v1/dashboard/summary` — authenticated placeholder dashboard data

No real credentials are included. Do not commit `.env` files.
