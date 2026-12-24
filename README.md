# PeopleFlow

Cross-department initiative coordination. See `CLAUDE.md` for the specification.

## Local development

Prerequisites: Docker Desktop, Python 3.12, Node 20+.

```bash
cp .env.example .env          # then fill in real values (JWT_SECRET >= 32 chars)
docker compose up -d db       # Postgres on 127.0.0.1:5433, creates peopleflow + peopleflow_test

cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
python -m app.seed            # resets demo data (Sample data)
uvicorn app.main:app --reload # http://localhost:8000, docs at /docs
pytest                        # runs against TEST_DATABASE_URL, never DATABASE_URL

cd ../frontend
npm install
npm run dev                   # http://localhost:5173
```

Windows PowerShell 5.1 does not support `&&`; run the commands one per line, or use `;`.

All configuration comes from the repository-root `.env` (or real environment
variables, which take precedence): `DATABASE_URL`, `TEST_DATABASE_URL`,
`JWT_SECRET`, `CORS_ORIGIN`, `SEED_PASSWORD`, `VITE_API_URL`, plus
`POSTGRES_PASSWORD` for docker-compose.

Demo logins (password = `SEED_PASSWORD`):
- `onboarding.manager@org-a.example` owns the initiative: creates and assigns tasks, links dependencies, resolves blockers.
- `product.employee@org-a.example` gives the Product → Onboarding handoff; `onboarding.employee@org-a.example` receives it
  (the Onboarding task cannot start until that handoff is accepted).
- `presales.manager@org-a.example` resolves blockers assigned to Pre-sales.
- `hr@org-a.example` is HR: creates initiatives and nominates people (e.g. nominate `product.manager@org-a.example`,
  who then accepts or declines on their work page). The owner marks participations completed and completes the initiative.
- `hr@org-b.example` belongs to the other organization.
- `hr@org-c.example` is HR in Organization C, the scenario organization that `python -m app.seed` always adds: five
  initiatives built from templates, with planted problems. Its HR and managers have a Portfolio page
  (e.g. `integration.manager@org-c.example`). See `DEMO_GUIDE.md`, section 3.8.

## Deploying to EC2 (Ubuntu 24.04 or newer)

Postgres runs in Docker (bound to localhost), the API runs under systemd on
127.0.0.1:8000, and nginx serves the built frontend and proxies `/api` and
`/health` on the same origin. `deploy/setup.sh` does all the server work and
is safe to re-run; no git, Node.js or GitHub is needed on the server.

1. Security group: allow 22 (your IP only) and 80. Do not open 5433 or 8000.
2. Build the frontend locally for same-origin API calls:
   ```powershell
   cd frontend
   $env:VITE_API_URL = '/'
   npm run build
   ```
   Build from PowerShell as shown. Git Bash rewrites `VITE_API_URL=/` to `C:/Program Files/Git/`, which
   breaks sign-in on the deployed site; check that `frontend/dist/assets/*.js` does not contain
   `Program Files`. The demo password is never compiled into the frontend or shown on the login page.
   Share the server's `SEED_PASSWORD` with visitors directly.
3. Package the project without secrets and copy it over (Windows 10+ ships `tar`, `ssh` and `scp`):
   ```powershell
   tar -czf peopleflow.tgz --exclude=./.env --exclude=./backend/.venv --exclude=./frontend/node_modules --exclude=__pycache__ --exclude=.pytest_cache --exclude=./.vscode .
   scp -i <key.pem> peopleflow.tgz ubuntu@<host>:/tmp/
   ```
4. Unpack and run the setup on the server:
   ```bash
   sudo mkdir -p /opt/peopleflow && sudo tar -xzf /tmp/peopleflow.tgz -C /opt/peopleflow
   sudo bash /opt/peopleflow/deploy/setup.sh <public-ip-or-dns>
   ```
   The script adds swap on small instances, installs Docker, nginx and Python,
   creates `/opt/peopleflow/.env` once with generated secrets (mode 600, never
   printed), starts PostgreSQL, migrates and seeds the database on the first
   run (`--reseed` as a second argument resets the demo data), and installs the
   systemd and nginx configuration.
5. Verify: `curl http://<host>/health` returns `{"status":"ok"}`, then sign in
   through the browser. The demo password is `SEED_PASSWORD` in
   `/opt/peopleflow/.env` on the server (`sudo grep SEED_PASSWORD /opt/peopleflow/.env`).

To redeploy a change, repeat steps 2 to 4; existing secrets and data are kept
(the script only re-seeds with `--reseed`).

Tokens travel in the Authorization header, so put the site behind HTTPS
(e.g. a domain plus `certbot --nginx`) before using it with anything but demo data.
