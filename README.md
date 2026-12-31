# BrandForge AI

Turn one blog post into 10 platform-specific social media posts tailored to a brand's voice.

## Features

- **Account & brand management:** Register/login with JWT, create/edit/delete brand profiles (`tone`, `writing_style`, `guidelines`, `preferredCTA`, `avoidWords`, `previousPosts`).
- **Campaign generation:** Paste a blog post to generate 10 posts in one request: **LinkedIn (3), Instagram (2), X (3), Facebook (2)**.
- **Brand-voice RAG:** Stores brand guidelines, previous posts, and approved posts in Qdrant and retrieves relevant examples per platform during generation.
- **Post editing & feedback loop:** Filter posts by platform tab, edit `content`/`hashtags`/`cta` inline, copy to clipboard, **Approve/Reject** posts (approved posts are indexed back into Qdrant), and regenerate individual posts (up to 3 attempts per post).
- **Guardrails & failure handling:** Checks for avoid words, enforces the 3/2/3/2 distribution with Pydantic, targets X's 280-char limit (combined with hashtags and CTA), uses `X-Internal-Key` between Node and Python, and returns readable `409`/`502`/`503`/`504` errors.

## Architecture

```mermaid
flowchart LR
  User["Browser (User)"] --> FE["React Frontend (:5173)"]
  FE -->|"HTTP + Bearer JWT"| BE["Node / Express API (:5000)"]
  BE --> Mongo["MongoDB Atlas"]
  BE -->|"HTTP + X-Internal-Key"| AI["FastAPI AI Service (:8000)"]
  AI --> Gemini["Google Gemini API"]
  AI --> Qdrant["Qdrant (:6333, brand_voice)"]
```

**RAG flow**
1. **Ingest:** When a brand is created/updated, Node sends `guidelines` and `previousPosts` to `POST /ingest-brand-data`. Python splits text (`CHUNK_SIZE=1000`, `CHUNK_OVERLAP=200`), embeds with `gemini-embedding-2-preview`, and upserts points into Qdrant (`brand_voice`) tagged with `brandId`, `documentType`, and `platform`.
2. **Retrieve:** During generation or regeneration, Python queries Qdrant filtered by `brandId` for guideline chunks (`RAG_TOP_K_GUIDELINES=3`) and platform-specific `previous_post` / `approved_post` examples (`RAG_TOP_K_POSTS=3`).
3. **Feedback:** When a user marks a post `approved`, Node calls `POST /index-approved-post` so future runs for that brand can retrieve it. Deleting a brand or campaign triggers `DELETE /brand-data/{brandId}` with optional scoped filters.

## Tech Stack

- **Frontend (`frontend/`):** React `19.0.0`, Vite `6.1.0`, React Router `7.1.5`, Tailwind CSS `4.0.6`, Axios `1.7.9`, Lucide React `0.475.0`.
- **Backend (`backend/`):** Node.js (ES modules), Express `4.21.2`, Mongoose `8.9.5`, `jsonwebtoken` `9.0.2`, `bcryptjs` `2.4.3`, `express-validator` `7.2.1`, `helmet` `8.0.0`, `cors` `2.8.5`, `express-rate-limit` `7.5.0`, `morgan` `1.10.0`, Axios `1.22.0`.
- **AI Service (`ai-service/`):** Python, FastAPI `>=0.109.0`, Pydantic `>=2.6.0`, `google-genai` `>=1.0.0`, `langchain-google-genai` `4.6.0`, `langchain-qdrant` `1.2.0`, `langchain-text-splitters` `1.2.0`, `qdrant-client` `1.15.1`, Uvicorn `>=0.27.0`.
- **Databases:** MongoDB Atlas (app data), Qdrant in Docker (vector store, collection `brand_voice`).

## Project Structure

```text
marketer.ai/
├── frontend/                  React + Vite UI
│   └── src/                   pages, components, context, api, hooks, utils
├── backend/                   Express + MongoDB API
│   ├── scripts/               api-smoke-test.mjs, qdrant-failure-test.mjs
│   └── src/                   app.js, server.js, config, routes, controllers, services, models, validators, middleware, utils
├── ai-service/                FastAPI + Gemini + Qdrant service
│   ├── app/                   main.py, api, core, schemas, prompts, rag, services
│   ├── evals/                 run_rag_ab.py, retrieval_eval.py, code_metrics.py, llm_judge.py, data/
│   ├── evals/results/         Saved eval outputs (gitignored)
│   └── tests/                 8 offline pytest test files
└── README.md
```

## Setup

### Prerequisites
- Node.js (npm), Python 3.x, Docker (for Qdrant)
- A MongoDB Atlas cluster URI and a Google Gemini API key

### 1. Start Qdrant (Docker)
```powershell
docker run -d -p 6333:6333 -p 6334:6334 qdrant/qdrant
```

### 2. Environment variables
Copy each service's `.env.example` to `.env` and fill in your values (never commit `.env`):

- **`ai-service/.env.example`:** `GEMINI_API_KEY`, `GEMINI_MODEL`, `AI_SERVICE_KEY`, `QDRANT_URL`, `QDRANT_API_KEY`, `QDRANT_COLLECTION`, `EMBEDDING_MODEL`, `CHUNK_SIZE`, `CHUNK_OVERLAP`, `RAG_TOP_K_POSTS`, `RAG_TOP_K_GUIDELINES`
- **`backend/.env.example`:** `PORT`, `NODE_ENV`, `MONGODB_URI`, `JWT_SECRET`, `JWT_EXPIRES_IN`, `CORS_ORIGIN`, `AI_SERVICE_URL`, `AI_SERVICE_KEY`, `AI_SERVICE_TIMEOUT_MS`
- **`frontend/.env.example`:** `VITE_API_URL`

`AI_SERVICE_KEY` must match in `backend/.env` and `ai-service/.env`.

### 3. Run the three services

**AI Service (`:8000`):**
```powershell
cd ai-service
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload --port 8000
```

**Backend (`:5000`):**
```powershell
cd backend
npm install
copy .env.example .env
npm run dev
```

**Frontend (`:5173`):**
```powershell
cd frontend
npm install
copy .env.example .env
npm run dev
```

## API Summary

### Node Backend (`http://localhost:5000/api`)
General limit: `100` requests / 15 min on `/api`. Auth limit: `20` requests / 15 min on `/api/auth`.

| Method | Endpoint | Auth | Purpose |
| --- | --- | --- | --- |
| `GET` | `/api/health` | Public | Server and MongoDB status |
| `POST` | `/api/auth/register` | Public | Register user, return JWT |
| `POST` | `/api/auth/login` | Public | Login user, return JWT |
| `GET` | `/api/auth/me` | Bearer | Current user |
| `POST` / `GET` | `/api/brands` | Bearer | Create / list user's brands |
| `GET` / `PUT` / `DELETE` | `/api/brands/:id` | Bearer | Get / update / cascade-delete brand |
| `POST` / `GET` | `/api/campaigns` | Bearer | Create / list user's campaigns |
| `GET` / `DELETE` | `/api/campaigns/:id` | Bearer | Get / cascade-delete campaign |
| `POST` | `/api/campaigns/:id/generate` | Bearer | Generate 10 posts via FastAPI |
| `GET` | `/api/campaigns/:id/posts` | Bearer | List generated posts for campaign |
| `GET` / `PUT` | `/api/posts/:id` | Bearer | Get / edit a post |
| `PATCH` | `/api/posts/:id/status` | Bearer | Set status (`approved` / `rejected`) |
| `POST` | `/api/posts/:id/regenerate` | Bearer | Regenerate one post (max 3 attempts) |

### Python AI Service (`http://localhost:8000`)
Internal routes require the `X-Internal-Key` header.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Service and Qdrant readiness |
| `POST` | `/generate-content` | Generate 10 structured posts |
| `POST` | `/regenerate-post` | Regenerate one post |
| `POST` | `/ingest-brand-data` | Chunk, embed, and upsert brand docs |
| `DELETE` | `/brand-data/{brandId}` | Delete brand/campaign/post vectors |
| `POST` | `/index-approved-post` | Index an approved post into Qdrant |

## Key Design Decisions

- **Strict service boundaries:** Only Node connects to MongoDB and handles user auth. Python never receives `userId`; Qdrant filters strictly by `brandId` (plus `platform` / `documentType`).
- **Ownership & `404` over `403`:** `userId` always comes from the verified JWT. Missing or unowned resources return `404` so resource IDs are not leaked.
- **No mass assignment & generic login errors:** Brand updates whitelist fields; wrong email and wrong password both return `401`.
- **Cascade deletes:** Deleting a brand explicitly deletes its campaigns and generated posts (and Node requests Qdrant cleanup).
- **Plain Python evaluation:** Uses plain Python scripts and a blinded Gemini judge instead of Ragas or DeepEval to keep things transparent and easy to inspect.
- **LangGraph dropped:** A single structured generation call with RAG and validation is simpler to debug and maintain for this app.

## Evaluation

Results are saved under `ai-service/evals/results/` (gitignored). All datasets are **synthetic** (`eval-` brand IDs).
Default generation model in `ai-service/app/core/config.py` is `gemini-3.5-flash-lite` (run JSONs do not store the model name). Blinded LLM judge model is `gemini-3.1-flash-lite` (`temperature=0.1`).

### 1. Normal A/B (`rag-ab`) — full brand profile
Dataset: 2 synthetic brands (12 previous + 2 approved posts each), 2 blogs, 2 runs per condition = **8 runs (80 posts) per condition**.

- **Code metrics (`rag-ab/code_metrics.json`):**

| Metric | A (`no_context`) | B (`rag`) |
| --- | ---: | ---: |
| Runs succeeded / 3-2-3-2 ok | `8/8` / `8/8` | `8/8` / `8/8` |
| X over 280 chars / Avoid-word hits | `0` / `0` | `0` / `0` |
| Extra numbers to review (avg) | `0.25` | `0.00` |
| 8+ copied words posts (avg) | `0.00` | `0.38` |
| CTA repeated in `content` (avg) | `0.38` | `0.75` |
| Near-duplicate pairs / Cross-brand terms | `0` / `0` | `0` / `0` |

- **Blinded LLM judge (`rag-ab/judge_summary.json`, `avg (min–max)`):**

| Metric | A (`no_context`) | B (`rag`) |
| --- | ---: | ---: |
| Faithfulness (posts w/ claims) | `1.00` (68) | `0.992` (65) |
| Answer relevance (1–5) | `4.90 (4.7–5.0)` | `4.81 (4.6–5.0)` |
| Platform fit (1–5) | `4.80 (4.4–5.0)` | `4.78 (4.4–5.0)` |
| Brand voice (1–5) | `4.80 (4.4–5.0)` | `4.74 (4.4–5.0)` |
| Clarity (1–5) | `4.97 (4.8–5.0)` | `4.97 (4.8–5.0)` |
| Key-point coverage | `1.00 (1.0–1.0)` | `1.00 (1.0–1.0)` |
| Repetition (1–5, higher = better) | `4.38 (4–5)` | `4.25 (4–5)` |

### 2. Thin-Profile A/B (`rag-ab-thin`)
Designed **after** the normal A/B showed little difference near the ceiling. `run_rag_ab.py --thin-profile` strips `tone` (`[]`), `writing_style` (`"Not specified"`), and `guidelines` (`""`) from the generator prompt for both A and B (keeping `brandName`, `description`, `industry`, `targetAudience`, `preferredCTA`, and `avoidWords`). Same sample size: **8 runs (80 posts) per condition**.

- **Stats (`rag-ab-thin/stats.json`):** `8/8` succeeded and passed 3/2/3/2 in both A and B; `0` X > 280 chars; `0` avoid-word hits; numbers to review avg `0.38` (A) vs `0.00` (B); 8+ copied words avg `0.00` (A) vs `0.12` (B).
- **Blinded LLM judge (`rag-ab-thin/judge_summary.json`, `avg (min–max)`):**

| Metric | A (`no_context`) | B (`rag`) |
| --- | ---: | ---: |
| Faithfulness (posts w/ claims) | `1.00` (68) | `1.00` (63) |
| Answer relevance (1–5) | `4.89 (4.8–5.0)` | `4.85 (4.4–5.0)` |
| Platform fit (1–5) | `4.74 (4.4–5.0)` | `4.78 (4.4–5.0)` |
| Brand voice (1–5) | `4.25 (3.8–4.5)` | `4.50 (4.2–4.8)` |
| Clarity (1–5) | `5.00 (5.0–5.0)` | `5.00 (5.0–5.0)` |
| Key-point coverage | `1.00 (1.0–1.0)` | `1.00 (1.0–1.0)` |
| Repetition (1–5, higher = better) | `4.13 (3–5)` | `4.25 (4–5)` |

On this small synthetic test (`n=8` runs/condition, judged by `gemini-3.1-flash-lite` with no human ratings), adding RAG showed little difference when `tone`, `writing_style`, and `guidelines` were already in the prompt (`4.80` vs `4.74`). When those three fields were removed, average brand-voice scores were slightly higher with RAG (`4.50` vs `4.25`), though per-run ranges overlapped (`4.2–4.8` vs `3.8–4.5`).

### 3. Retrieval (`rag-ab/retrieval_eval.json`)
Dataset: 2 synthetic brands × 2 platforms (`LinkedIn`, `X`) × 8 queries = **32 evaluations** (`top_k=3`), compared against a random baseline. **Cross-brand hits: `0`.**

| Brand & Platform (`n=8`) | Recall@5 (base) | MRR@5 (base) | Ctx Prec@5 (base) | Ctx Recall@3 (base) |
| --- | ---: | ---: | ---: | ---: |
| `eval-ret-brand-a \| LinkedIn` | `0.9375 (0.2496)` | `1.0 (0.3803)` | `0.9375 (0.1349)` | `0.75 (0.1498)` |
| `eval-ret-brand-a \| X` | `0.9375 (0.2496)` | `1.0 (0.3803)` | `0.925 (0.1349)` | `0.75 (0.1498)` |
| `eval-ret-brand-b \| LinkedIn` | `0.875 (0.2487)` | `1.0 (0.3774)` | `0.85 (0.134)` | `0.6562 (0.1483)` |
| `eval-ret-brand-b \| X` | `0.9375 (0.2487)` | `1.0 (0.3774)` | `0.8755 (0.134)` | `0.6562 (0.1483)` |

### Reproduce evaluation
```powershell
Set-Location ai-service
python evals/retrieval_eval.py                         # Qdrant + embedding calls
python evals/code_metrics.py                           # offline
python evals/run_rag_ab.py --yes                       # normal A/B (live Gemini + Qdrant)
python evals/run_rag_ab.py --thin-profile --yes        # thin A/B (live Gemini + Qdrant)
python evals/llm_judge.py --model gemini-3.1-flash-lite # 16 judge calls (normal set)
```

## Testing

```powershell
# Offline Python tests (mocks + in-memory Qdrant; no API calls)
Set-Location ai-service
python -m pytest tests -v

# Backend smoke/isolation script (requires running backend + MongoDB)
node backend/scripts/api-smoke-test.mjs
# Include live generate / approve / reject / regen-limit checks (4 Gemini calls):
node backend/scripts/api-smoke-test.mjs --with-llm

# Manual Qdrant outage/failure script
node backend/scripts/qdrant-failure-test.mjs
```

`ai-service/tests/` contains 8 test files covering schemas, prompts, API errors, RAG isolation, retrieval/code metrics, eval timeouts, and edge-case failure handling (`test_stop6_gaps.py`).

## Known Limitations

- **Small synthetic evaluation:** 2 brands and 8 runs per condition catch regressions and show direction, not statistical proof.
- **No human voice ratings:** `blind_human_sample.md` was generated in both result folders, but ratings were not completed; judge scores show ceiling effects.
- **No Qdrant re-sync after outage:** If Qdrant is down during ingest/approve/delete, MongoDB succeeds and vectors are not automatically re-synced later.
- **JWT in `localStorage`:** Simple for learning, but readable by JS (XSS risk). Production apps should move to `HttpOnly`, `Secure`, `SameSite` cookies.
- **Model default mismatch:** `ai-service/app/core/config.py` defaults `GEMINI_MODEL` to `gemini-3.5-flash-lite`, while `ai-service/.env.example` sets `gemini-3.8-flash`.
- **Eval run metadata:** Run JSONs do not store the generator model name or token usage.
- **Smoke test cleanup:** There is no `DELETE /api/auth/me` route, so throwaway test users created by `api-smoke-test.mjs` remain in MongoDB (their brands and campaigns are removed).

## Future Work

- **Langfuse** observability and tracing for generation, RAG retrieval, token usage, and latency.
- Background retry / re-sync job for Qdrant after temporary outages.
- `HttpOnly` cookie auth and `DELETE /api/auth/me`.
- Larger real-world evaluation set with blind human ratings.
