# Hexa Guard – AI Regulatory Change & Compliance Copilot

Hexaware Designathon · Track 1. Scope: [docs/PROBLEM_STATEMENT.md](docs/PROBLEM_STATEMENT.md) · Design & contracts: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · Team rules: [CLAUDE.md](CLAUDE.md)

Reads regulator circulars (PDF) → extracts obligations **with the exact clause, page and a verified quote** → maps them to the company's policies and
controls → flags gaps with severity → drafts tasks and policy redlines → a **compliance officer approves / edits / rejects every finding** → owners upload
evidence → everything lands in a **tamper-evident audit trail**.

## Run it (ONE port: the backend serves the website too)
```bash
cp .env.example .env          # then put your OpenRouter keys in LLM_API_KEYS (comma-separated)
./start.sh                    # → http://localhost:8000      (API docs: /api/docs)
./stop.sh                     # stop it   (logs: .run/regpilot.log)
```
`start.sh` creates the Python env on first use and starts FastAPI in the background (`PORT=9000 ./start.sh` for another port; `./start.sh --rebuild` rebuilds the frontend). The built frontend (`frontend/dist`) is committed, so **no Node is needed to run**.
Manual: `cd backend && python -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/uvicorn app.main:app --port 8000`.

| Stack | |
|---|---|
| Frontend | Vite 8 · React 19 · TypeScript · Tailwind 4 (+ Hexaware design tokens) · TanStack Query · React Router |
| Backend | Python 3.11+ · FastAPI · SQLModel · **SQLite** (`backend/data/app.db`) · pdfplumber |
| LLM | OpenRouter (OpenAI-compatible), several keys with automatic fallback, free chat models |

## What's in the box
- **5 real public circulars** in `backend/data/circulars/` (DPDP Act 2023, DPDP Rules 2025, RBI IT Governance MD 2023, SEBI CSCRF 2024, IRDAI Info & Cyber Security Guidelines 2023; large ones are page excerpts, see each `.meta.json`).
- **No mock data ships with the app.** It starts empty (users: `admin@example.com`, `compliance@example.com`). Load your own data in this order: Admin → Policy Library (upload handbook `.md`), Admin → Control Register (upload `.csv`), Admin → Settings (company profile), then Compliance Officer → Upload (circular PDFs). A fictional handbook/register for tests lives in `backend/tests/fixtures/`. Real regulator PDFs we downloaded are in `backend/data/circulars/` (RBI, SEBI, IRDAI, DPDP) and can be uploaded from the Upload screen.
- **3 demo roles** (top-bar switcher): Compliance Officer · Employee (control owners, e.g. DPO) · Admin. Roles are enforced by the backend. *Demo sign-in only, with no passwords. Use SSO for production.*

## Five-minute demo script
1. **Compliance Officer → Dashboard**: DPDP Act already analysed. Open **Circulars → DPDP Act**: plain-English summary, 36 obligations, click a **citation chip** → source clause with the quote highlighted + "Citation verified".
2. **Review Queue** (lowest confidence first). Open the breach-notification gap (Section 8(6)): regulator quote left, AI interpretation right. Press **E**, change the owner to the DPO, add a comment, **Save & approve** → task issued.
3. **Employee (Kavitha Nair, DPO) → My Tasks**: upload evidence → **Submit for verification**.
4. Back as Officer → **Gaps & Actions** → *Mark verified*. **Policy Updates**: approve a redline → a new policy version is published.
5. **Audit Trail**: every AI step (model + prompt version) and human decision, with "Chain integrity: verified". **Ask Policy**: "Can I email a customer's PAN card to a vendor?"

## Analysing circulars (the AI step) and the free-quota limit ⚠️
Upload a PDF (or pick a sample) on **Upload circular → Analyse**, or from a terminal: `cd backend && .venv/bin/python scripts/warm_cache.py`.
One circular ≈ 50–80 AI calls the first time, then ~0 (every answer is cached in `backend/data/cache`, so demos and re-runs are instant and offline).

**OpenRouter free keys allow only ~50 free-model requests per day each** (1000/day once the account has ≥ 10 credits). When every key is used up, the app says so
and nothing is lost; run again after 00:00 UTC or add credits. Status of the shipped DB: **DPDP Act analysed; the other four circulars are registered and waiting for quota.**

## Commands
```bash
cd backend && .venv/bin/python -m pytest -q                 # 27 tests (guardrails, pipeline with a simulated LLM, RBAC, review flow)
cd backend && .venv/bin/ruff check app tests scripts        # lint
cd backend && .venv/bin/python scripts/check_env.py         # pre-flight: .env, LLM, SQLite, data
cd backend && .venv/bin/python scripts/warm_cache.py        # analyse every circular not analysed yet (resumable)
cd backend && .venv/bin/python scripts/reset_demo.py        # wipe DB/uploads/evidence (STOP the server first!). --analyse replays from cache
cd frontend && npm install && npm run dev                   # dev UI on :5173 (proxies /api to :8000)
cd frontend && npm run lint && npm run build                # rebuild frontend/dist after UI changes, then commit dist
```
⚠️ `reset_demo.py` deletes the analysed data; the cache only replays prompts that are **byte-identical** (changing the ingest, prompts or clause numbering invalidates it).

## Safety rails (what the tests prove)
Every finding carries a clause ref, page and verbatim quote **verified in code** (unverified → confidence ≤ 0.30, approval blocked) · confidence on everything ·
agents can only create `pending_review` records; only a human decision can approve/edit/reject (comment required for edit/reject) · tasks reach owners only after approval ·
hash-chained append-only audit with model and prompt version · mapping IDs validated against the real policy/control registry · Ask Policy answers only from published policies.

## Deploying
Run it as one process on any host with a **persistent disk** (VM, Render/Railway/Fly with a volume, Azure App Service…): `./start.sh`.
Vercel's serverless filesystem is ephemeral, so SQLite data would be lost there (the old `vercel.json` files are legacy).

## Sign-in (SSO)
Set `AZURE_AD__CLIENT_ID`, `AZURE_AD__CLIENT_SECRET`, `AZURE_AD__TENANT_ID`, `PUBLIC_BASE_URL` and `SSO_ADMIN_EMAILS` in `.env`, and register `<PUBLIC_BASE_URL>/api/auth/callback` as a **Web** redirect URI in the Azure app. Leave the client id empty for the demo role switcher.

## Deploy on Render (one service + persistent disk)
1. Push the repo to GitHub (`.env` is git-ignored; never commit keys).
2. Render -> New -> **Blueprint** -> select the repo. It reads `render.yaml` (web service, 1 GB disk mounted at `/var/data`, `DATA_DIR=/var/data`).
3. Enter the secrets Render asks for: `LLM_API_KEYS`, `AZURE_AD__CLIENT_ID`, `AZURE_AD__CLIENT_SECRET`, `AZURE_AD__TENANT_ID`, `SSO_ADMIN_EMAILS`.
4. After the first deploy, add `https://<your-service>.onrender.com/api/auth/callback` as a **Web** redirect URI in the Azure app registration.
5. Open the site, sign in, then as Admin upload the handbook and control register. Run one instance only (SQLite).
