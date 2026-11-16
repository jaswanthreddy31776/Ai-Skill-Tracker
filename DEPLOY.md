# Deploying

Needs: always-on hosting (so reminders fire), a **persistent disk** for `/data` (SQLite), HTTPS (hosts give this free).

## Before you deploy
- Do **not** upload `.env` (it holds your key). Put the key in the host's *environment variables* instead.
- Set `ADMIN_PASSWORD` (strong) and `SECRET_KEY` (random). `SEED_DEMO=0` is already set in the Dockerfile (no demo student).
- Keep `ENABLE_CODE_RUNNER=0` on a public server. The runner is not a sandbox.
- Run exactly one worker (already set): reminders run inside it.

## Option A: Render (easiest, about $7/month)
1. Push this folder to a private GitHub repo (`.env` is git-ignored).
2. Render → New → Blueprint → pick the repo (uses `render.yaml`). Fill `ADMIN_PASSWORD` and `OPENROUTER_API_KEY`.
3. Open the URL Render gives you and sign in as `admin`.
The free plan sleeps when idle, so reminders will not fire. Use the paid plan.

## Option B: Any VPS with Docker (Hetzner, DigitalOcean, AWS Lightsail…)
```
docker build -t tracker .
docker run -d --restart unless-stopped -p 8000:8000 -v tracker-data:/data \
  -e SECRET_KEY=$(openssl rand -hex 32) -e ADMIN_PASSWORD='choose-a-strong-one' \
  -e OPENROUTER_API_KEY='sk-or-...' -e LLM_MODEL=openai/gpt-4o-mini tracker
```
Put Caddy or nginx in front for HTTPS (Caddy: `yourdomain.com { reverse_proxy localhost:8000 }`).

## Option C: Railway / Fly.io
Same Dockerfile; add a volume mounted at `/data` and the same environment variables.

## After deploying
- Sign in as admin → Students → create accounts (or let students sign up; switch that off in Settings).
- Admin → Settings → *Test the AI*.
- Students set their ntfy topic in Account and press *Send a test now*.
- Back up `/data/tracker.db` regularly (copy the file).
- Reminders use the server time zone: the Dockerfile sets `TZ=Asia/Kolkata`.
