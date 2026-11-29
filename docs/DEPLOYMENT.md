# Deployment Guide (`VeritasRoute`)

Run **VeritasRoute** locally with zero Docker, in Docker Compose with Redis, or live on a public URL for free/low cost.

---

## 1. Local Development (Zero Docker — Windows / Mac / Linux)

```bash
uv sync --all-groups
uv run uvicorn veritasroute.api.app:app --reload --port 8000
```

Open `http://localhost:8000/` to use the built-in **Interactive Demo UI**.

By default (`CACHE_BACKEND=sqlite`, `LLM_PROVIDER=mock`), everything runs offline with zero API keys.

### Optional: Connect a Real Free/Cheap LLM API
Copy `.env.example` to `.env` and set:

```env
LLM_PROVIDER=openai_compat
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_API_KEY=your_groq_key_here
LLM_MODEL=llama-3.1-8b-instant
```

(Works identically with **Gemini OpenAI-compat**, **OpenRouter**, **Ollama** at `http://localhost:11434/v1`, or **vLLM**.)

---

## 2. Containerized Run (Docker + Redis)

```bash
docker compose up --build
```

This starts:
- `redis:7-alpine` with a healthcheck
- `veritasroute` (`CACHE_BACKEND=redis`) waiting until Redis is healthy

Check readiness:
- `GET http://localhost:8000/health` (process liveness)
- `GET http://localhost:8000/ready` (verifies active Redis/SQLite connectivity)

---

## 3. Going Live on a Public Resume Link (\$0–\$5/month)

### Option A: Render / Hugging Face Docker Spaces (\$0 Free Tier)
1. Push this repository to GitHub (GitHub Actions in `.github/workflows/ci.yml` will automatically run `ruff`, `pyright`, `pytest`, USR eval checks, and `docker build`).
2. Create a new **Web Service (Docker)** on Render (or a **Docker Space** on Hugging Face) pointing to your GitHub repo.
3. Set environment variables in the platform dashboard:
   - `CACHE_BACKEND=sqlite` (or attach a free Redis URL via `CACHE_BACKEND=redis` + `REDIS_URL=...`)
   - `LLM_PROVIDER=openai_compat` (or `mock` for deterministic zero-key demo)
   - `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`
   - `RATE_LIMIT_RPM=30` (protects your free API quota from public traffic)

### Option B: Linux VPS (\$4–\$5/mo, Always Awake + HTTPS)
1. SSH into an Ubuntu VPS with Docker installed.
2. Clone your repo, create `.env`, and run `docker compose up -d`.
3. Put **Caddy** in front for automatic HTTPS:
   ```caddyfile
   demo.yourdomain.com {
       reverse_proxy localhost:8000
   }
   ```
