# BrandForge AI — Architecture

> Last updated from repository code. Every statement about current behavior is verified against the files cited (`path:line`). Sections describing Phases 4, 5, and 6 are explicitly labeled **Planned**.

---

## 1. Overview and Build Status

BrandForge AI takes a single pasted blog article and generates **10 platform-specific social media posts** tailored to a user's brand voice:

- **LinkedIn:** 3 posts
- **Instagram:** 2 posts
- **X:** 3 posts
- **Facebook:** 2 posts

The system is split into three separate services: a **React frontend**, a **Node.js / Express backend** backed by **MongoDB Atlas**, and a **Python FastAPI AI service** that calls **Google Gemini**.

| Phase / Component | Status | Notes |
| --- | --- | --- |
| Phase 1 — `ai-service/` core generation & Pydantic schemas | **Built** | CLI (`ai-service/main.py`) + `generate_social_posts()` + avoid-word checker |
| Phase 2 — `backend/` auth, Brand CRUD, Campaign CRUD | **Built** | Express + Mongoose + JWT + `express-validator` |
| Phase 2 — `frontend/` auth, dashboard, brand & campaign forms | **Built** | React 19 + Vite + Tailwind CSS v4 + React Router + Axios |
| Phase 3 — FastAPI HTTP endpoints (`/health`, `/generate-content`, `/regenerate-post`) | **Built** | Protected by `X-Internal-Key` header |
| Phase 3 — Backend generation, post editing, single-post regeneration | **Built** | Atomic locks, rollback on failure, error mapping (`502`/`503`/`504`) |
| Phase 3 — Frontend generation flow, platform tabs, `PostCard` | **Built** | Inline edit, regenerate (max 3), copy, Approve/Reject (restored in `adb278a`) |
| Phase 4 — RAG pipeline (Qdrant + embeddings + chunking + Node sync) | **Built** | Collection `brand_voice`; `brand_guideline`, `previous_post`, `approved_post`; `brandId`-only filter (no `userId` in Python/Qdrant) |
| Phase 5 — LangGraph workflow (planner, generator, evaluator, refiner) | **Planned** | Target design in [Section 16](#16-planned-designs-phases-46) |
| Phase 6 — LangSmith tracing, Docker Compose, cloud deployment | **Planned** | Target design in [Section 16](#16-planned-designs-phases-46) |

---

## 2. System Context

### Actors and External Systems

| Actor / System | Role | Talks To |
| --- | --- | --- |
| **Marketer / Developer (User)** | Registers, defines brand voices, pastes blogs, triggers generation, edits/regenerates/copies posts | React frontend (browser) |
| **MongoDB Atlas** | Managed document database storing users, brands, campaigns, and generated posts | Node/Express backend only |
| **Google Gemini API** | LLM generating structured JSON for blog summaries and social posts | Python FastAPI AI service only |
| **Qdrant** *(Planned — Phase 4)* | Vector database storing brand-scoped chunks (guidelines, previous posts) | Python FastAPI AI service only |
| **LangSmith** *(Planned — Phase 6)* | Observability/tracing for LangGraph runs and LLM calls | Python FastAPI AI service only |

```text
+--------------------+
|   Browser (User)   |
+---------+----------+
          | HTTPS / JSON + Bearer JWT
          v
+--------------------+
|  React Frontend    |  (Vite dev server: :5173)
+---------+----------+
          | HTTP / JSON + Bearer JWT
          v
+--------------------+        +--------------------+
| Node/Express API   |------->|   MongoDB Atlas    |
|   (:5000)          |        |  (users, brands,   |
+---------+----------+        |  campaigns, posts) |
          |                   +--------------------+
          | HTTP / JSON + X-Internal-Key
          v
+--------------------+        +--------------------+
| FastAPI AI Service |------->| Google Gemini API  |
|   (:8000)          |        +--------------------+
+----+----------+----+
     |          |
     | (Planned)| (Planned)
     v          v
+---------+  +-----------+
| Qdrant  |  | LangSmith |
+---------+  +-----------+
```

---

## 3. Container Architecture

Each container has a strict boundary so database ownership, authentication, and LLM logic do not leak across services.

| Container | Technology | Owns | Never Does |
| --- | --- | --- | --- |
| **Frontend** (`frontend/`) | React 19, Vite 6, Tailwind v4, React Router 7, Axios, Lucide | UI, forms, client routing, storing JWT in `localStorage`, calling backend API | Never calls FastAPI, MongoDB, or Gemini directly; never enforces security |
| **Backend** (`backend/`) | Node.js (ES modules), Express 4, Mongoose 8, JWT, `bcryptjs`, `express-validator` | User auth, ownership checks (`userId`), CRUD, atomic locks, calling FastAPI, persisting posts | Never calls Gemini directly; never trusts `userId` from request body |
| **AI Service** (`ai-service/`) | Python, FastAPI, Pydantic v2, `google-genai`, Uvicorn | Prompt building, Gemini calls, Pydantic output validation, avoid-word checks, retry on transient LLM errors | Never connects to MongoDB; never receives `userId` or browser JWTs |
| **MongoDB Atlas** | MongoDB | Persistent source of truth for `users`, `brands`, `campaigns`, `generatedposts` | Never accessed by frontend or AI service |
| **Qdrant** *(Planned)* | Vector DB | Embedded brand documents/previous posts filtered by `userId` + `brandId` | Never accessed by browser or Node |
| **Gemini API** | Google GenAI | Structured JSON generation matching Pydantic schemas | Never receives user credentials or internal secrets |

### Today vs Target

- **Today (Phases 1–3):** 3 local processes (`:5173`, `:5000`, `:8000`) + MongoDB Atlas + Gemini API. Node sends brand metadata and blog content straight to FastAPI in a single request.
- **Target (Phases 4–6):** Same 3 application containers + **Qdrant** (vector retrieval for `previousPosts` and `guidelines`) + **LangGraph** workflow inside `ai-service/` + **LangSmith** tracing, orchestrated locally via **Docker Compose**.

---

## 4. Layered View of Each Service

### Backend (`backend/src/`)

```text
backend/src/
├── server.js          Entry point: connectDB() then app.listen(env.port)
├── app.js             Express app, security middleware, rate limits, route mounts
├── config/
│   ├── db.js          Mongoose connection helper
│   └── env.js         dotenv load + required env var check (MONGODB_URI, JWT_SECRET)
├── middleware/
│   ├── auth.js        protect(): verifies Bearer JWT, loads req.user
│   ├── validate.js    Collects express-validator results into 400 ApiError
│   ├── notFound.js    Forwards unmatched routes as 404 ApiError
│   └── errorHandler.js Maps CastError, 11000, ValidationError, ApiError -> JSON
├── routes/            Express routers wiring auth, validators, controllers
├── validators/        express-validator chains for browser inputs
├── controllers/       Ownership checks, atomic locks, CRUD, HTTP responses
├── services/
│   └── generationService.js  Maps Brand/Campaign/Post to FastAPI JSON payloads
├── models/            Mongoose schemas (User, Brand, Campaign, GeneratedPost)
└── utils/
    ├── aiClient.js    Axios client for FastAPI + error code mapping (502/503/504)
    └── ApiError.js    Operational error class (statusCode, message, errors)
```

#### Request Path Through Node Middleware (`backend/src/app.js:19-90`)

```text
Incoming HTTP Request
  -> helmet()                         (security headers, line 19)
  -> cors({ origin, credentials })    (CORS allowlist, lines 22-27)
  -> express.json({ limit: "1mb" })   (body parser, line 30)
  -> morgan("dev")                    (development only, lines 33-35)
  -> apiLimiter (/api, 100 / 15m)     (lines 38-48)
  -> [if /api/auth] authLimiter (20 / 15m, lines 51-63)
  -> Router (authRoutes | brandRoutes | campaignRoutes | postRoutes)
       -> protect()                   (all routes except register/login/health)
       -> express-validator chains
       -> validate()                  (returns 400 on input errors)
       -> controller handler
  -> notFound()                       (404 ApiError, line 89)
  -> errorHandler()                   (central JSON response, line 90)
```

### AI Service (`ai-service/`)

```text
ai-service/
├── main.py                        Phase 1 CLI runner (still functional)
├── requirements.txt               fastapi, google-genai, pydantic, python-dotenv, uvicorn
├── app/
│   ├── main.py                    FastAPI app instantiation + router include
│   ├── api/routes.py              Endpoints, X-Internal-Key guard, retry wrapper
│   ├── core/config.py             dotenv loader, GEMINI_API_KEY, GEMINI_MODEL, AI_SERVICE_KEY
│   ├── schemas/
│   │   ├── brand.py               BrandProfile
│   │   ├── blog.py                BlogInput, BlogSummary
│   │   └── post.py                Platform, REQUIRED_PLATFORM_COUNTS, SocialPost, GeneratedPostsResponse
│   ├── prompts/generator_prompts.py  SYSTEM_PROMPT, REGENERATE_SYSTEM_PROMPT, builders
│   └── services/generation_service.py  Gemini calls + avoid-word regex checks
└── tests/
    ├── test_phase1.py             Unit tests for Pydantic schemas & avoid-word helper
    └── test_phase3_api.py         API tests for Phase 3 FastAPI routes
```

### Frontend (`frontend/src/`)

```text
frontend/src/
├── main.jsx           StrictMode -> BrowserRouter -> AuthProvider -> App
├── App.jsx            Route definitions (public-only, protected, fallback *)
├── api/axios.js       Shared Axios instance, JWT request & 401 response interceptors
├── context/AuthContext.jsx  Session restore (/auth/me), login, register, logout
├── hooks/useFetch.js  Generic GET hook returning { data, loading, error, refetch }
├── utils/apiErrors.js formatApiError() and formatGenerateError()
├── pages/             Home, Login, Register, Dashboard, BrandForm, CampaignCreate, CampaignDetail, NotFound
└── components/        Navbar, ProtectedRoute, PublicOnlyRoute, BrandCard, PostTabs, PostCard, TagInput, Spinner, ErrorMessage
```

---

## 5. Data Architecture

Only `backend/` connects to MongoDB Atlas (`backend/src/config/db.js:8-16`). Mongoose pluralizes model names into collections: `users`, `brands`, `campaigns`, and `generatedposts`.

### Entity-Relationship Diagram (Current — MongoDB)

```mermaid
erDiagram
    USERS ||--o{ BRANDS : owns
    USERS ||--o{ CAMPAIGNS : owns
    USERS ||--o{ GENERATED_POSTS : owns
    BRANDS ||--o{ CAMPAIGNS : "used by"
    BRANDS ||--o{ GENERATED_POSTS : "referenced by"
    CAMPAIGNS ||--o{ GENERATED_POSTS : produces

    USERS {
        ObjectId _id PK
        string name
        string email UK
        string password "bcrypt(12), select:false"
        date createdAt
        date updatedAt
    }

    BRANDS {
        ObjectId _id PK
        ObjectId userId FK
        string brandName "unique per userId"
        string description
        string industry
        string targetAudience
        string[] tone
        string writingStyle
        string[] preferredCTA
        string[] avoidWords
        string guidelines
        object[] previousPosts "platform, content"
        date createdAt
        date updatedAt
    }

    CAMPAIGNS {
        ObjectId _id PK
        ObjectId userId FK
        ObjectId brandId FK
        string title
        string blogContent
        mixed blogSummary
        string status "draft|processing|completed|failed"
        date createdAt
        date updatedAt
    }

    GENERATED_POSTS {
        ObjectId _id PK
        ObjectId campaignId FK
        ObjectId brandId FK
        ObjectId userId FK
        string platform "LinkedIn|Instagram|X|Facebook"
        string content
        string[] hashtags
        string cta
        number regenerationCount "default 0, min 0"
        boolean isRegenerating "default false"
        mixed evaluation "default {}, unused"
        date createdAt
        date updatedAt
    }
```

### Indexes

| Collection | Index | Purpose | Source |
| --- | --- | --- | --- |
| `users` | `{ email: 1 }` (unique) | Prevent duplicate accounts, fast login lookup | `backend/src/models/User.js:16` |
| `brands` | `{ userId: 1 }` | Filter brands by owner | `backend/src/models/Brand.js:30` |
| `brands` | `{ userId: 1, brandName: 1 }` (unique) | Prevent duplicate brand names per user | `backend/src/models/Brand.js:98` |
| `campaigns` | `{ userId: 1, createdAt: -1 }` | List a user's campaigns newest-first | `backend/src/models/Campaign.js:47` |
| `generatedposts` | `{ campaignId: 1 }`, `{ brandId: 1 }`, `{ userId: 1 }` | Fast ownership/cascade deletes | `backend/src/models/GeneratedPost.js:10,16,22` |
| `generatedposts` | `{ campaignId: 1, platform: 1 }` | Query posts by campaign and platform | `backend/src/models/GeneratedPost.js:65` |

### Cascade Deletes (Application-Level)

MongoDB does not enforce foreign-key cascades, so Node controllers delete children explicitly:

- **Delete Brand** (`backend/src/controllers/brandController.js:107-127`): Calls `Brand.findOneAndDelete({ _id, userId })`, then `Promise.all([Campaign.deleteMany({ brandId, userId }), GeneratedPost.deleteMany({ brandId, userId })])`.
- **Delete Campaign** (`backend/src/controllers/campaignController.js:70-90`): Calls `Campaign.findOneAndDelete({ _id, userId })`, then `GeneratedPost.deleteMany({ campaignId, userId })`.

### Planned Qdrant Collection *(Planned — Phase 4)*

| Item | Planned Design |
| --- | --- |
| Collection name | `brand_knowledge` (single shared collection with strict payload filtering) |
| Vector payload | Chunked text from `brand.guidelines` and `brand.previousPosts` |
| Metadata payload | `userId`, `brandId`, `sourceType` (`guideline` \| `previous_post`), `platform` (optional), `chunkIndex` |
| Mandatory query filter | Every retrieval must filter by both `userId` and `brandId` (no cross-brand/cross-user leakage) |

---

## 6. Sequence Flows (From Real Code)

### 6.1 Register / Login / Session Restore

```mermaid
sequenceDiagram
    participant B as Browser (AuthContext)
    participant N as Express Backend
    participant M as MongoDB

    Note over B,M: Register (POST /api/auth/register)
    B->>N: { name, email, password }
    N->>N: registerValidator + validate()
    N->>M: User.findOne({ email })
    alt email exists
        N-->>B: 409 Account already exists
    else new email
        N->>M: User.create(...) (pre-save bcryptjs hash, cost 12)
        N->>N: jwt.sign({ userId }, jwtSecret, { expiresIn: "7d" })
        N-->>B: 201 { token, user }
        B->>B: localStorage.setItem("token", token)
    end

    Note over B,M: Login (POST /api/auth/login)
    B->>N: { email, password }
    N->>M: User.findOne({ email }).select("+password")
    N->>N: comparePassword()
    alt invalid email or password
        N-->>B: 401 Invalid email or password
    else valid
        N-->>B: 200 { token, user }
    end

    Note over B,M: Session Restore (on app mount)
    B->>N: GET /api/auth/me (Authorization: Bearer <token>)
    N->>N: protect() verifies JWT + User.findById(decoded.userId)
    alt valid token & user exists
        N-->>B: 200 { user }
    else invalid/expired token or deleted user
        N-->>B: 401
        B->>B: removeItem("token"), setUser(null)
    end
```

Sources: `backend/src/controllers/authController.js:16-79`, `backend/src/middleware/auth.js:9-36`, `backend/src/models/User.js:33-43`, `frontend/src/context/AuthContext.jsx:12-51`.

### 6.2 Create Brand

1. User submits `BrandForm` (`frontend/src/pages/BrandForm.jsx:95-115`) → `POST /api/brands`.
2. `protect()` attaches `req.user` (`backend/src/routes/brandRoutes.js:20`).
3. `createBrandValidator` + `validate()` check required fields, array shapes, and lengths (`backend/src/validators/brandValidators.js:16-74`).
4. `createBrand` calls `pickAllowedFields(req.body)` and sets `brandData.userId = req.user._id` (`backend/src/controllers/brandController.js:30-35`).
5. `Brand.create(brandData)` inserts into MongoDB; duplicate `(userId, brandName)` triggers code `11000` → `409` (`backend/src/middleware/errorHandler.js:15-21`).
6. Returns `201 { success, message, data: { brand } }`; frontend navigates to `/dashboard`.

### 6.3 Create Campaign

1. User submits `CampaignCreate` (`Save Draft` or `Save & Generate Posts`, `frontend/src/pages/CampaignCreate.jsx:29-74`) → `POST /api/campaigns`.
2. `createCampaignValidator` checks `brandId` (MongoId), `title` (≤ 200 chars), and `blogContent` (non-empty).
3. `createCampaign` verifies ownership of the brand: `Brand.findOne({ _id: brandId, userId: req.user._id })` → `404` if missing or owned by another user (`backend/src/controllers/campaignController.js:12-15`).
4. `Campaign.create({ userId: req.user._id, brandId: brand._id, title, blogContent })` defaults `status` to `"draft"` (`backend/src/models/Campaign.js:38`).
5. Returns `201 { success, message, data: { campaign } }`.

### 6.4 Generate 10 Posts (Atomic Lock & Cleanup)

```mermaid
sequenceDiagram
    participant B as Browser
    participant N as Express Backend
    participant M as MongoDB
    participant A as FastAPI AI Service
    participant G as Gemini API

    B->>N: POST /api/campaigns/:id/generate
    N->>M: Campaign.findOne({ _id, userId })
    alt not found / not owned
        N-->>B: 404 Campaign not found
    end
    N->>M: Brand.findOne({ _id: campaign.brandId, userId })
    alt brand missing
        N-->>B: 404 Brand not found
    end
    N->>M: findOneAndUpdate({ _id, userId, status: { $in: ["draft", "failed"] } }, { $set: { status: "processing" } })
    alt no document updated
        N-->>B: 409 Generation already in progress or completed
    end
    N->>A: POST /generate-content (X-Internal-Key)
    A->>A: verify_internal_key() (hmac.compare_digest)
    A->>G: generate_content(response_schema=GeneratedPostsResponse)
    Note over A,G: Retries once on transient errors (429/5xx/ConnectionError/TimeoutError)
    G-->>A: JSON string
    A->>A: GeneratedPostsResponse.model_validate_json() + find_avoid_word_violations()
    A-->>N: 200 { blogSummary, posts[10], avoidWordViolations }
    alt success
        N->>M: GeneratedPost.insertMany(postDocs)
        N->>M: Campaign.findOneAndUpdate({ _id, userId }, { status: "completed", blogSummary })
        N-->>B: 200 { campaign, posts, avoidWordViolations }
    else any error in try block
        N->>M: GeneratedPost.deleteMany({ campaignId, userId })
        N->>M: Campaign.findOneAndUpdate({ _id, userId }, { status: "failed" })
        N-->>B: 502 / 503 / 504 (ValidationError mapped to 502)
    end
```

Sources: `backend/src/controllers/campaignController.js:96-193`, `backend/src/services/generationService.js:17-25`, `backend/src/utils/aiClient.js:24-64`, `ai-service/app/api/routes.py:147-162`, `ai-service/app/services/generation_service.py:55-83`.

### 6.5 Get Posts

1. `CampaignDetail` only calls `useFetch("/campaigns/${id}/posts")` when `campaign?.status === "completed"` (`frontend/src/pages/CampaignDetail.jsx:29`).
2. `getCampaignPosts` verifies campaign ownership with `Campaign.findOne({ _id, userId })` → `404` if missing (`backend/src/controllers/campaignController.js:196-202`).
3. Queries `GeneratedPost.find({ campaignId, userId }).sort({ createdAt: 1, _id: 1 })` (`backend/src/controllers/campaignController.js:204-207`).
4. Returns `200 { success: true, count: posts.length, data: { posts } }`.

### 6.6 Edit Post

1. User clicks **Edit** in `PostCard`, edits `content`, comma-separated `hashtags`, and `cta`, and submits (`frontend/src/components/PostCard.jsx:37-64`).
2. `PUT /api/posts/:id` runs `protect()`, `postIdValidator`, `updatePostValidator`, `validate()`.
3. `pickAllowedPostFields(req.body)` whitelists only `content`, `hashtags`, `cta` (`backend/src/controllers/postController.js:8-19`). Empty update object returns `400`.
4. `GeneratedPost.findOneAndUpdate({ _id, userId }, { $set: updates }, { new: true, runValidators: true })` → `404` if missing.
5. Returns `200 { success: true, message, data: { post } }`; `PostCard` triggers `onPostUpdated()` (`refetchPosts`).

### 6.7 Regenerate Post (Limit, Atomic Lock, Rollback)

```mermaid
sequenceDiagram
    participant B as Browser (PostCard)
    participant N as Express Backend
    participant M as MongoDB
    participant A as FastAPI AI Service
    participant G as Gemini API

    B->>N: POST /api/posts/:id/regenerate ({ instruction? })
    N->>M: GeneratedPost.findOne({ _id, userId })
    alt not found
        N-->>B: 404 Post not found
    else regenerationCount >= 3
        N-->>B: 429 Maximum regeneration limit (3) reached
    else isRegenerating === true
        N-->>B: 409 Post regeneration is already in progress
    end
    N->>M: Load Brand & Campaign (both filtered by userId)
    N->>M: findOneAndUpdate({ _id, userId, regenerationCount: { $lt: 3 }, isRegenerating: { $ne: true } }, { $inc: { regenerationCount: 1 }, $set: { isRegenerating: true } })
    alt lock failed (race condition)
        N->>M: Re-read post
        N-->>B: 429 if count >= 3, else 409
    end
    N->>A: POST /regenerate-post (X-Internal-Key)
    A->>G: generate_content(response_schema=SocialPost)
    G-->>A: JSON string
    A->>A: SocialPost.model_validate_json() + platform match check + avoid-word check
    A-->>N: 200 { post, avoidWordViolations }
    alt success
        N->>M: findOneAndUpdate({ _id, userId }, { $set: { content, hashtags, cta, isRegenerating: false } }, { new: true, runValidators: true })
        N-->>B: 200 { post, avoidWordViolations }
    else any error in try block
        N->>M: findOneAndUpdate({ _id, userId }, { $inc: { regenerationCount: -1 }, $set: { isRegenerating: false } })
        N-->>B: error mapped by errorHandler (502/503/504 or 400 on ValidationError)
    end
```

Sources: `backend/src/controllers/postController.js:7,72-180`, `backend/src/services/generationService.js:27-43`, `ai-service/app/api/routes.py:165-193`, `ai-service/app/services/generation_service.py:86-124`.

---

## 7. State Machines

### 7.1 Campaign Status (`backend/src/models/Campaign.js:3`)

```mermaid
stateDiagram-v2
    [*] --> draft : POST /api/campaigns
    draft --> processing : POST /generate (atomic guard)
    failed --> processing : POST /generate (atomic guard)
    processing --> completed : insertMany OK
    processing --> failed : any error (after deleteMany cleanup)
    completed --> [*]
    draft --> [*] : DELETE /api/campaigns/:id
    failed --> [*] : DELETE /api/campaigns/:id
```

| Transition | Guard / Atomic Condition | Failure Behavior |
| --- | --- | --- |
| `draft` → `processing` | `status: { $in: ["draft", "failed"] }` (`campaignController.js:121`) | `409` conflict |
| `failed` → `processing` | `status: { $in: ["draft", "failed"] }` (`campaignController.js:121`) | `409` conflict |
| `processing` → `completed` | `GeneratedPost.insertMany` succeeds (`campaignController.js:150-161`) | Moves to `failed` |
| `processing` → `failed` | Any thrown error inside `try` (`campaignController.js:174-188`) | Cleans up partial posts with `deleteMany` |

### 7.2 Post Regeneration State (`backend/src/controllers/postController.js:7,82-176`)

Post approval/rejection status was removed; a post now only tracks `regenerationCount` (`0..3`) and `isRegenerating` (`true|false`).

```mermaid
stateDiagram-v2
    [*] --> idle : created (count = 0, isRegenerating = false)
    idle --> regenerating : POST /regenerate (atomic count < 3 && isRegenerating != true; count++)
    regenerating --> idle : success (isRegenerating = false; content/hashtags/cta updated)
    regenerating --> idle : error (rollback: count--, isRegenerating = false)
    idle --> exhausted : count == 3 (UI disables Regenerate; API returns 429)
```

---

## 8. API Reference

### 8.1 Node/Express Backend (`http://localhost:5000/api`)

All endpoints return JSON in the shape `{ success, message?, count?, data?, errors? }`. All routes except `/health`, `/auth/register`, and `/auth/login` require `Authorization: Bearer <jwt>`.

| Method | Path | Auth | Rate Limit | Validator | Controller | Source |
| --- | --- | --- | --- | --- | --- | --- |
| `GET` | `/api/health` | Public | `apiLimiter` | None | Inline handler | `backend/src/app.js:69-86` |
| `POST` | `/api/auth/register` | Public | `apiLimiter` + `authLimiter` | `registerValidator` | `register` | `backend/src/routes/authRoutes.js:12` |
| `POST` | `/api/auth/login` | Public | `apiLimiter` + `authLimiter` | `loginValidator` | `login` | `backend/src/routes/authRoutes.js:13` |
| `GET` | `/api/auth/me` | Bearer JWT | `apiLimiter` + `authLimiter` | None | `getMe` | `backend/src/routes/authRoutes.js:14` |
| `POST` | `/api/brands` | Bearer JWT | `apiLimiter` | `createBrandValidator` | `createBrand` | `backend/src/routes/brandRoutes.js:22` |
| `GET` | `/api/brands` | Bearer JWT | `apiLimiter` | None | `getBrands` | `backend/src/routes/brandRoutes.js:23` |
| `GET` | `/api/brands/:id` | Bearer JWT | `apiLimiter` | `brandIdValidator` | `getBrandById` | `backend/src/routes/brandRoutes.js:24` |
| `PUT` | `/api/brands/:id` | Bearer JWT | `apiLimiter` | `brandIdValidator`, `updateBrandValidator` | `updateBrand` | `backend/src/routes/brandRoutes.js:25` |
| `DELETE` | `/api/brands/:id` | Bearer JWT | `apiLimiter` | `brandIdValidator` | `deleteBrand` | `backend/src/routes/brandRoutes.js:26` |
| `POST` | `/api/campaigns` | Bearer JWT | `apiLimiter` | `createCampaignValidator` | `createCampaign` | `backend/src/routes/campaignRoutes.js:22` |
| `GET` | `/api/campaigns` | Bearer JWT | `apiLimiter` | None | `getCampaigns` | `backend/src/routes/campaignRoutes.js:23` |
| `GET` | `/api/campaigns/:id` | Bearer JWT | `apiLimiter` | `campaignIdValidator` | `getCampaignById` | `backend/src/routes/campaignRoutes.js:24` |
| `DELETE` | `/api/campaigns/:id` | Bearer JWT | `apiLimiter` | `campaignIdValidator` | `deleteCampaign` | `backend/src/routes/campaignRoutes.js:25` |
| `POST` | `/api/campaigns/:id/generate` | Bearer JWT | `apiLimiter` | `campaignIdValidator` | `generateCampaignPosts` | `backend/src/routes/campaignRoutes.js:26` |
| `GET` | `/api/campaigns/:id/posts` | Bearer JWT | `apiLimiter` | `campaignIdValidator` | `getCampaignPosts` | `backend/src/routes/campaignRoutes.js:27` |
| `GET` | `/api/posts/:id` | Bearer JWT | `apiLimiter` | `postIdValidator` | `getPostById` | `backend/src/routes/postRoutes.js:20` |
| `PUT` | `/api/posts/:id` | Bearer JWT | `apiLimiter` | `postIdValidator`, `updatePostValidator` | `updatePost` | `backend/src/routes/postRoutes.js:21` |
| `POST` | `/api/posts/:id/regenerate` | Bearer JWT | `apiLimiter` | `postIdValidator`, `regeneratePostValidator` | `regeneratePost` | `backend/src/routes/postRoutes.js:22-28` |

### 8.2 Python FastAPI AI Service (`http://localhost:8000`)

| Method | Path | Auth Header | Request Schema | Response Schema | Source |
| --- | --- | --- | --- | --- | --- |
| `GET` | `/health` | Public | None | `dict[str, str]` (`status`, `model`) | `ai-service/app/api/routes.py:136-142` |
| `POST` | `/generate-content` | `X-Internal-Key` | `GenerateContentRequest` | `GenerateContentResponse` | `ai-service/app/api/routes.py:147-162` |
| `POST` | `/regenerate-post` | `X-Internal-Key` | `RegeneratePostRequest` | `RegeneratePostResponse` | `ai-service/app/api/routes.py:165-193` |

Note: Both `POST` endpoints are plain `def` (not `async def`), so FastAPI executes blocking `google-genai` SDK calls in its worker threadpool instead of blocking the event loop (`ai-service/app/api/routes.py:145-148`).

---

## 9. AI Service Internals

### 9.1 Pydantic Schemas

| Schema | File | Key Rules |
| --- | --- | --- |
| `BrandProfile` | `ai-service/app/schemas/brand.py:4-17` | `populate_by_name=True`; camelCase aliases (`brandName`, `targetAudience`, `writingStyle`, `preferredCTA`, `avoidWords`); `tone` and `preferred_cta` require `min_length=1`; `guidelines` optional |
| `BlogInput` | `ai-service/app/schemas/blog.py:4-19` | `title`, `content` `min_length=1` + `field_validator` rejecting whitespace-only strings |
| `BlogSummary` | `ai-service/app/schemas/blog.py:21-30` | `topic`, `mainMessage`, `keyPoints` (non-empty list), `targetAudience`, `keyTakeaways` (non-empty list) |
| `Platform` | `ai-service/app/schemas/post.py:8` | `Literal["LinkedIn", "Instagram", "X", "Facebook"]` |
| `SocialPost` | `ai-service/app/schemas/post.py:18-24` | `platform: Platform`, `content` (`min_length=1`), `hashtags: list[str]`, `cta` (`min_length=1`) |
| `GeneratedPostsResponse` | `ai-service/app/schemas/post.py:27-56` | `blogSummary` + `posts`; `model_validator(mode="after")` enforces exactly **10 posts** with exact counts **LinkedIn 3, Instagram 2, X 3, Facebook 2** |
| `GenerateContentRequest` / `Response` | `ai-service/app/api/routes.py:24-38` | Wraps `brand`, `blog`; response extends `GeneratedPostsResponse` with `avoidWordViolations` |
| `RegeneratePostRequest` / `Response` | `ai-service/app/api/routes.py:41-61` | Wraps `brand`, `blog`, `platform`, `currentPost`, optional `instruction` (`max_length=500`); response has `post` + `avoidWordViolations` |

### 9.2 Prompts (`ai-service/app/prompts/generator_prompts.py`)

- `SYSTEM_PROMPT` (lines 5–24): Sets role as BrandForge AI, enforces faithfulness (no invented stats/facts), brand voice, avoid-words ban, preferred CTAs, distinct angles, exact 3/2/3/2 platform breakdown, and JSON output matching the schema.
- `build_generation_prompt(brand, blog)` (lines 27–58): Renders `=== BRAND PROFILE ===`, `=== REQUIRED OUTPUT DISTRIBUTION ===` (derived from `REQUIRED_PLATFORM_COUNTS`), and `=== SOURCE BLOG ===`.
- `REGENERATE_SYSTEM_PROMPT` (lines 61–73): Single-post rewrite instructions enforcing faithfulness, voice, avoid words, exact platform match, and fresh angle.
- `build_regeneration_prompt(...)` (lines 76–116): Adds `=== CURRENT POST TO REGENERATE ===` and `=== USER INSTRUCTION ===` (with a default fallback if `instruction` is blank).

### 9.3 `generate_social_posts()` and `regenerate_social_post()` (`ai-service/app/services/generation_service.py`)

1. Creates Gemini client via `get_genai_client()` and resolves model via `model_name or get_gemini_model()` (`config.py:23-30`).
2. Calls `client.models.generate_content(...)` with:
   - `system_instruction`: `SYSTEM_PROMPT` or `REGENERATE_SYSTEM_PROMPT`
   - `response_mime_type="application/json"`
   - `response_schema`: `GeneratedPostsResponse` (for 10 posts) or `SocialPost` (for 1 post)
3. Raises `RuntimeError("Gemini returned an empty response.")` if `response.text` is empty (`generation_service.py:80-81,116-117`).
4. Parses and validates JSON with `model_validate_json(response.text)`.
5. For regeneration only, verifies `regenerated.platform == platform`; raises `RuntimeError` on mismatch (`generation_service.py:120-123`).

### 9.4 Avoid-Word Detection (`ai-service/app/services/generation_service.py:16-52`)

- `find_post_avoid_word_violations()` concatenates `post.content`, `post.cta`, and `' '.join(post.hashtags)` and checks each non-empty phrase with word-boundary regex `rf"\b{re.escape(cleaned)}\b"` (`re.IGNORECASE`).
- `find_avoid_word_violations()` runs it across all 10 posts labeled `Post #1`..`Post #10`.
- **Important:** Violations are returned as warnings in `avoidWordViolations`; they do **not** block or retry generation.

### 9.5 Retry and Error Mapping (`ai-service/app/api/routes.py:80-133`)

`_run_with_single_retry(operation)` attempts the Gemini call at most **twice** (`range(2)`):

| Exception Caught | Retried? | FastAPI HTTP Code | Detail Message |
| --- | --- | --- | --- |
| `ValidationError`, `RuntimeError` | No | `502` | `AI model returned an invalid response format.` |
| `ValueError` (e.g., missing `GEMINI_API_KEY`) | No | `502` | `AI service is not properly configured.` |
| `ServerError`, `ConnectionError`, `TimeoutError`, `APIError` (`429`, `500`, `502`, `503`, `504`) | **Yes (1 retry)** | On 2nd failure: `504` if timeout, else `502` | Timeout or generic AI failure message |
| Other `APIError` (e.g., 4xx) / unexpected `Exception` | No | `504` if timeout (`408`/`504`), else `502` | Timeout or generic AI failure message |
| Missing/wrong `X-Internal-Key` | N/A | `401` | `Unauthorized` (`routes.py:76-77`) |
| Missing `AI_SERVICE_KEY` env var | N/A | `500` | `AI service internal key is not configured.` (`routes.py:70-74`) |
| `currentPost.platform != platform` | N/A | `422` | `currentPost.platform must match the requested platform.` (`routes.py:171-175`) |

---

## 10. Node-to-FastAPI Contract

### 10.1 Payload Mapping (`backend/src/services/generationService.js:3-43`)

`mapBrandToAiPayload(brand)` strips MongoDB internals (`_id`, `userId`, `createdAt`, `updatedAt`, `__v`) and omits `previousPosts`:

| MongoDB Field | FastAPI Payload Field | Notes |
| --- | --- | --- |
| `brand.brandName` | `brand.brandName` | String |
| `brand.description` | `brand.description` | String |
| `brand.industry` | `brand.industry` | String |
| `brand.targetAudience` | `brand.targetAudience` | String |
| `brand.tone` | `brand.tone` | `string[]` |
| `brand.writingStyle` | `brand.writingStyle` | String |
| `brand.preferredCTA` | `brand.preferredCTA` | `string[]` |
| `brand.avoidWords` | `brand.avoidWords` | `brand.avoidWords \|\| []` |
| `brand.guidelines` | `brand.guidelines` | `brand.guidelines \|\| null` |
| `brand.previousPosts` | *(not sent)* | Stored in MongoDB, reserved for Phase 4 RAG |
| `campaign.title` | `blog.title` | String |
| `campaign.blogContent` | `blog.content` | String |
| *(never sent)* | `userId` | Python never receives `userId` |

For `/regenerate-post`, Node additionally sends: `platform: post.platform`, `currentPost: { platform, content, hashtags, cta }`, and `instruction: instruction || null`.

### 10.2 Headers and Timeout (`backend/src/utils/aiClient.js:5-34`)

- `Content-Type: application/json`
- `X-Internal-Key: env.aiServiceKey`
- Base URL: `env.aiServiceUrl` (default `http://localhost:8000`)
- Timeout: `env.aiServiceTimeoutMs` (default `120000` ms)

### 10.3 Error Mapping Table (`backend/src/utils/aiClient.js:24-64`)

| Condition in `aiClient.js` | Node HTTP Status | Message Returned to Browser |
| --- | --- | --- |
| `!env.aiServiceKey` (line 25) | `502` | `AI service is not configured on the backend` |
| `error.code === "ECONNABORTED"` \| `"ETIMEDOUT"` \| upstream `504` (lines 38-44) | `504` | `AI service timed out. Please try again.` |
| No response + code in `ECONNREFUSED`, `ENOTFOUND`, `ECONNRESET`, `EAI_AGAIN`, `EHOSTUNREACH` (lines 13-19, 47-52) | `503` | `AI service is currently unavailable. Please try again later.` |
| Any HTTP error response from Python (`401`, `422`, `500`, `502`, etc.) (lines 55-57) | `502` | `AI service failed to process the request.` |
| Any other network/client error (lines 59-62) | `503` | `AI service is currently unavailable. Please try again later.` |

---

## 11. Validation Ownership

Target rule: **each check lives in one layer.**

| Layer | Owns | Examples |
| --- | --- | --- |
| **express-validator** (`backend/src/validators/`) | Browser input shape, types, required fields, lengths, MongoId format | `registerValidator`, `createBrandValidator`, `createCampaignValidator`, `updatePostValidator`, `regeneratePostValidator` |
| **Pydantic / FastAPI** (`ai-service/app/schemas/`) | AI-service input contract + LLM output validation | `BlogInput` non-blank check, `GeneratedPostsResponse` exact 10 posts & 3/2/3/2 counts, `SocialPost` non-empty `content`/`cta` and valid `Platform` |
| **Mongoose** (`backend/src/models/`) | Database safety net, unique indexes, and persistence invariants | `unique` email, unique `(userId, brandName)`, `GeneratedPost` required `platform`/`content`/`cta` so bad AI responses throw on `insertMany` or `runValidators: true` |
| **Node Controllers** (`backend/src/controllers/`) | Auth ownership, atomic state locks, business limits, failure cleanup | `userId` scoping, `404` on unowned resources, campaign `draft\|failed -> processing` lock, post `regenerationCount < 3` and `isRegenerating` lock |

### Duplicated Checks Found in Current Code

1. **Brand / Auth / Campaign field limits:** `name`, `password` length, `brandName`/`description`/`industry`/`targetAudience`/`writingStyle` max lengths, `tone`/`preferredCTA` non-empty arrays, and `title` max length are enforced in **both** `express-validator` (`authValidators.js`, `brandValidators.js`, `campaignValidators.js`) **and** Mongoose schemas (`User.js`, `Brand.js`, `Campaign.js`). This is minor and harmless as a DB safety net, though worth knowing.
2. **Array check before `insertMany`:** `campaignController.js:133-135` checks `if (!Array.isArray(aiData?.posts))` before mapping `aiData.posts` (prevents a `TypeError` before Mongoose runs).
3. **Platform match check:** `generation_service.py:120-123` checks `regenerated.platform != platform` (Python-internal safety check after Gemini responds; Node does not duplicate it).
4. **Input non-blank check:** `frontend` uses HTML `required` / `maxLength`, while `express-validator` and Pydantic `BlogInput.must_not_be_blank` also reject whitespace-only strings.

---

## 12. Security and Trust Boundaries

| Control | Implementation | Source |
| --- | --- | --- |
| **`userId` from JWT only** | `protect()` verifies Bearer JWT with `env.jwtSecret`, loads user from MongoDB, attaches `req.user`. Controllers never read `userId` from `req.body` or query params. | `backend/src/middleware/auth.js:9-32` |
| **404 instead of 403 for unowned resources** | Every resource lookup filters by `{ _id, userId: req.user._id }` and throws `ApiError(404, ...)` when missing, avoiding existence leaks. | `brandController.js:65-72`, `campaignController.js:52-59`, `postController.js:23-30` |
| **Field whitelisting** | `pickAllowedFields()` on brands; `pickAllowedPostFields()` on posts (`["content", "hashtags", "cta"]` only). Prevents mass assignment of `userId`, `platform`, `regenerationCount`, `isRegenerating`. | `brandController.js:6-28`, `postController.js:8-19` |
| **Password hashing & hiding** | `bcryptjs` cost factor `12` in pre-save hook; `password` has `select: false`. Login returns same generic `"Invalid email or password"` for both bad email and bad password. | `User.js:24,33-39`, `authController.js:46-51` |
| **Rate limiting** | `apiLimiter`: 100 requests / 15 min on `/api`. `authLimiter`: 20 requests / 15 min on `/api/auth`. | `backend/src/app.js:38-63` |
| **Security headers & CORS** | `helmet()` enabled; `cors({ origin: env.corsOrigin, credentials: true })`. Body parser limit `1mb`. | `backend/src/app.js:19-30` |
| **Internal service auth** | Node sends `X-Internal-Key`; FastAPI checks with `hmac.compare_digest` (constant-time compare to avoid timing attacks). | `aiClient.js:31-33`, `routes.py:64-77` |
| **Client JWT storage tradeoff** | JWT is stored in `localStorage` for simplicity in this learning build. **Tradeoff:** readable by JS (XSS risk). Production apps should switch to `HttpOnly`, `Secure`, `SameSite` cookies. | `frontend/src/context/AuthContext.jsx:38,48`, `frontend/README.md:40-42` |
| **Logging** | Backend uses `morgan("dev")` in `development` only and hides server error stack traces. `connectDB` logs only `conn.connection.host` (never full URI). FastAPI logs only exception class names (`type(exc).__name__`), not secrets or prompts. | `app.js:33-35`, `errorHandler.js:33-35`, `db.js:11`, `routes.py:103,109,116,119,124` |

---

## 13. Error Handling and Failure Flows

| Failure | Where Detected | HTTP Code | Campaign / Post State | What Browser Shows |
| --- | --- | --- | --- | --- |
| Missing/invalid form input | `express-validator` → `validate()` | `400` | Unchanged | Inline `ErrorMessage` with field-level `errors[]` |
| Missing/invalid/expired JWT | `protect()` (`auth.js:13-29`) | `401` | Unchanged | Axios clears token and redirects to `/login` (`axios.js:31-36`) |
| Wrong login email or password | `authController.js:49-51` | `401` | Unchanged | `"Invalid email or password"` (no redirect; auth endpoint excluded) |
| Duplicate email or `(userId, brandName)` | `authController.js:21-23` / MongoDB `11000` | `409` | Unchanged | Duplicate error message in `ErrorMessage` |
| Unowned or missing resource | Controllers | `404` | Unchanged | `"Brand not found"` / `"Campaign not found"` / `"Post not found"` |
| Duplicate generate while `processing` or `completed` | `campaignController.js:117-129` | `409` | Unchanged | `"Generation is already in progress or completed for this campaign."` |
| Regenerate while already `isRegenerating` | `postController.js:89-91,117-129` | `409` | Unchanged | `formatGenerateError` 409 message |
| Regenerate when `regenerationCount >= 3` | `postController.js:82-87,122-127` | `429` | Unchanged (`3`) | Button disabled at `0`; API message if forced |
| FastAPI service down / unreachable | `aiClient.js:47-52` | `503` | Campaign → `failed` (partial posts deleted); Post lock & count rolled back | `"The AI service is currently unavailable. Please try again later."` |
| AI request timeout | `aiClient.js:38-44` or `routes.py:118-123` | `504` | Campaign → `failed`; Post rolled back | `"Post generation timed out. Please try again."` |
| Wrong `AI_SERVICE_KEY`, invalid Gemini output, Gemini error | `routes.py:76-77,101-128` → `aiClient.js:55-57` | `502` | Campaign → `failed`; Post rolled back | `"The AI service encountered a problem generating posts. Please try again."` |
| Mongoose `ValidationError` on `insertMany` (bad AI shape) | `campaignController.js:184-186` | `502` | Campaign → `failed` (partial posts deleted) | Same `502` message via `formatGenerateError` |
| Mongoose `ValidationError` on `regeneratePost` update | `postController.js:141-176` → `errorHandler.js:24-31` | `400` | Post lock & count rolled back | `"Validation failed"` (see Section 20) |
| Rate limit exceeded | `apiLimiter` / `authLimiter` (`app.js:38-60`) | `429` | Unchanged | `"Too many requests, please try again later."` |

---

## 14. Frontend Architecture

### 14.1 Routes and Guards (`frontend/src/App.jsx:19-38`)

| Path | Guard | Page Component | Behavior |
| --- | --- | --- | --- |
| `/` | `PublicOnlyRoute` | `Home` | Redirects to `/dashboard` if logged in |
| `/login` | `PublicOnlyRoute` | `Login` | Redirects to `/dashboard` if logged in |
| `/register` | `PublicOnlyRoute` | `Register` | Redirects to `/dashboard` if logged in |
| `/dashboard` | `ProtectedRoute` | `Dashboard` | Redirects to `/login` if logged out |
| `/brands/new` | `ProtectedRoute` | `BrandForm` | Create mode (`useParams().id` undefined) |
| `/brands/:id/edit` | `ProtectedRoute` | `BrandForm` | Edit mode (`useParams().id` present) |
| `/campaigns/new` | `ProtectedRoute` | `CampaignCreate` | Save Draft or Save & Generate |
| `/campaigns/:id` | `ProtectedRoute` | `CampaignDetail` | Status-driven view + platform tabs |
| `*` | None | `NotFound` | Public 404 fallback |

### 14.2 State, Fetching, and Axios

- **`AuthContext` (`frontend/src/context/AuthContext.jsx`):** Holds `{ user, token, loading, login, register, logout }`. On mount, if `localStorage.token` exists, sets `loading=true` and calls `GET /api/auth/me` before rendering guarded routes.
- **`useFetch(url)` (`frontend/src/hooks/useFetch.js`):** Simple hook returning `{ data, loading, error, refetch }`. Passing `null` skips the request (used by `CampaignDetail` to skip `/posts` until `campaign.status === "completed"`).
- **Axios instance (`frontend/src/api/axios.js`):**
  - Base URL: `import.meta.env.VITE_API_URL || "http://localhost:5000/api"`.
  - Request interceptor attaches `Authorization: Bearer <token>` from `localStorage`.
  - Response interceptor catches `401` (except `/auth/login` and `/auth/register`), removes `token`, and sets `window.location.href = "/login"` if not already on `/login`.
- **No global state library** (no Redux, no React Query, no TypeScript, no UI kit).

### 14.3 Component Tree

```text
main.jsx (BrowserRouter -> AuthProvider)
└── App.jsx
    ├── Navbar (responsive desktop/mobile menu, Logout)
    └── Routes
        ├── PublicOnlyRoute -> Home | Login | Register
        ├── ProtectedRoute
        │   ├── Dashboard
        │   │   ├── BrandCard[] (Edit link, Delete w/ confirm)
        │   │   └── Campaign list (Link -> /campaigns/:id)
        │   ├── BrandForm (TagInput x3, previousPosts editor)
        │   ├── CampaignCreate (brand select, blog textarea, Save Draft / Save & Generate)
        │   └── CampaignDetail
        │       └── PostTabs (All | LinkedIn | Instagram | X | Facebook + counts)
        │           └── PostCard[] (inline Edit, Regenerate w/ attempts left, Copy)
        └── NotFound
```

### 14.4 How Stale Data Is Avoided

- After **delete brand**: `Dashboard` runs `Promise.all([refetchBrands(), refetchCampaigns()])` so cascade-deleted campaigns vanish immediately (`Dashboard.jsx:42`).
- After **generate posts** (success or error): `CampaignDetail` calls `refetchCampaign()` (and `refetchPosts()` on success) (`CampaignDetail.jsx:60-64`).
- After **edit or regenerate post**: `PostCard` calls `onPostUpdated()` which invokes `refetchPosts` in `CampaignDetail` (`PostCard.jsx:58,84`, `CampaignDetail.jsx:179`).
- While **processing**: `CampaignDetail` provides a manual **Refresh** button wired to `refetchCampaign` (no polling loop) (`CampaignDetail.jsx:158-165`).

---

## 15. Per-Feature Architecture

| Feature | Frontend Files | Backend Files | AI Service Files |
| --- | --- | --- | --- |
| **Brand Management** (CRUD + cascade delete) | `pages/Dashboard.jsx`, `pages/BrandForm.jsx`, `components/BrandCard.jsx`, `components/TagInput.jsx` | `routes/brandRoutes.js`, `validators/brandValidators.js`, `controllers/brandController.js`, `models/Brand.js` | *(None directly; brand payload sent at generation time)* |
| **Campaign & Blog Submission** (create draft, list, view, delete) | `pages/Dashboard.jsx`, `pages/CampaignCreate.jsx`, `pages/CampaignDetail.jsx` | `routes/campaignRoutes.js`, `validators/campaignValidators.js`, `controllers/campaignController.js`, `models/Campaign.js` | *(None)* |
| **Content Generation** (blog → 10 posts) | `pages/CampaignCreate.jsx`, `pages/CampaignDetail.jsx`, `utils/apiErrors.js` | `routes/campaignRoutes.js`, `controllers/campaignController.js`, `services/generationService.js`, `utils/aiClient.js`, `models/GeneratedPost.js` | `app/api/routes.py`, `app/schemas/brand.py`, `app/schemas/blog.py`, `app/schemas/post.py`, `app/prompts/generator_prompts.py`, `app/services/generation_service.py`, `app/core/config.py` |
| **Post Management** (view tabs, edit, regenerate, copy) | `pages/CampaignDetail.jsx`, `components/PostTabs.jsx`, `components/PostCard.jsx`, `utils/apiErrors.js` | `routes/postRoutes.js`, `validators/postValidators.js`, `controllers/postController.js`, `services/generationService.js`, `utils/aiClient.js`, `models/GeneratedPost.js` | `app/api/routes.py`, `app/prompts/generator_prompts.py`, `app/services/generation_service.py`, `app/schemas/post.py` |

---

## 16. Planned Designs (Phases 4–6)

> Phase 4 (`16.1`) is **Built**. Phases 5 and 6 below remain **Planned** and are not yet implemented in this repository.

### 16.1 RAG Ingestion & Retrieval Pipeline *(Built — Phase 4)*

Goal: ground generated posts in each brand's real writing samples (`brand.previousPosts`), approved generated posts (`GeneratedPost` with `status: "approved"`), and `brand.guidelines` using **Qdrant** and **Gemini embeddings** via LangChain.

```text
Ingestion:
  Brand create / update (guidelines or previousPosts changed)
    -> POST /ingest-brand-data (X-Internal-Key)
    -> FastAPI chunks guidelines with RecursiveCharacterTextSplitter (CHUNK_SIZE=1000, CHUNK_OVERLAP=200)
       and keeps each previous post as 1 chunk unless longer than CHUNK_SIZE
    -> Deletes existing brand_guideline + previous_post points for that brandId ONLY (preserves approved_post)
    -> Adds new chunks into Qdrant collection `brand_voice`
       with metadata under `metadata.*`: { brandId, documentType, platform?, chunkIndex }

Approved Post Indexing:
  Approve / edit approved post
    -> POST /index-approved-post (X-Internal-Key)
    -> Deletes existing approved_post point matching (brandId, postId), adds 1 fresh chunk
       with metadata under `metadata.*`: { brandId, documentType: "approved_post", platform, campaignId, postId }

Scoped Deletes:
  DELETE /brand-data/{brandId}[?postId=... | ?campaignId=...] (X-Internal-Key)
    -> postId: deletes only that approved_post point (on reject/pending/regenerate of approved post)
    -> campaignId: deletes only that campaign's approved_post points (on campaign delete)
    -> neither: deletes ALL points for that brandId (on brand delete)

Retrieval (during /generate-content and /regenerate-post):
  Query = blog title + first ~1500 chars of blog body
    -> Plain similarity_search() via QdrantVectorStore WITH MANDATORY metadata.brandId filter
    -> Guidelines: top RAG_TOP_K_GUIDELINES (default 3), documentType="brand_guideline"
    -> Examples: per platform, top RAG_TOP_K_POSTS (default 3), documentType in ["previous_post", "approved_post"]
    -> Empty brand / missing collection -> omits `=== BRAND CONTEXT (retrieved) ===` silently
    -> Qdrant or embedding failure at generation -> HTTP 502 (safe message, no content in logs)
    -> Qdrant or embedding failure on brand/post/campaign sync -> MongoDB change still saved, warning logged
```

**Security boundary:** There is **no `userId`** anywhere in Python or Qdrant. Node authenticates the user via JWT, loads the authorized `Brand` document from MongoDB, and sends only `String(brand._id)` over `X-Internal-Key`. One helper (`build_brand_filter()` in `ai-service/app/rag/vector_store.py`) constructs every Qdrant filter and always requires a non-empty `brandId`.

**Health endpoint:** `GET /health` remains public and always returns HTTP `200` with `status`, `model`, and `qdrant` (`"ok"` or `"unavailable"`, 2s timeout, never calls embeddings).

**Modules added in Phase 4:**
- `ai-service/app/rag/embeddings.py` — `GoogleGenerativeAIEmbeddings` factory (`task_type`: `retrieval_document` / `retrieval_query`)
- `ai-service/app/rag/vector_store.py` — `get_qdrant_client()`, `is_qdrant_reachable()`, `build_brand_filter()`, `ensure_collection()`
- `ai-service/app/rag/ingestion.py` — `build_brand_documents()`, `ingest_brand_data()`, `delete_brand_data()`
- `ai-service/app/rag/approved_posts.py` — `index_approved_post()`
- `ai-service/app/rag/retrieval.py` — `retrieve_brand_context()`
- `ai-service/app/schemas/rag.py` — `PreviousPostInput`, `IngestRequest`/`Response`, `DeleteBrandDataQuery`/`Response`, `IndexApprovedPostRequest`/`Response`, `BrandContext`

### 16.2 LangGraph Workflow *(Planned — Phase 5)*

Goal: replace the single-shot `generate_social_posts()` call with a stateful, bounded refinement graph inside `ai-service/`.

```mermaid
flowchart LR
    S(["Start"]) --> R["Retriever\n(RAG, brand-filtered)"]
    R --> P["Planner\n(blog summary + 10 post angles)"]
    P --> G["Generator\n(drafts 10 posts: 3/2/3/2)"]
    G --> E["Evaluator\n(brand voice, avoid-words,\nplatform rules, faithfulness)"]
    E -->|pass or max retries| O(["End: Validated Output"])
    E -->|fail & attempts < max| F["Refiner\n(fixes flagged posts only)"]
    F --> E
```

Planned graph state fields:

- `brand`: `BrandProfile`
- `blog`: `BlogInput`
- `retrieved_chunks`: `list[str]` (from Qdrant)
- `plan`: structured summary + angle plan for 10 posts
- `draft_posts`: `list[SocialPost]`
- `evaluation`: scores, avoid-word violations, rule failures (maps to existing unused `GeneratedPost.evaluation` field in `backend/src/models/GeneratedPost.js:56-59`)
- `attempt`: `int` (bounded loop counter so refinement cannot run forever)

### 16.3 LangSmith Tracing *(Planned — Phase 6)*

Enable LangSmith environment flags in `ai-service/` to trace LangGraph nodes, prompt inputs, retrieved RAG chunks, Gemini latency, token counts, and evaluation results without adding custom tracing code to Node.

### 16.4 Docker Compose Layout *(Planned — Phase 6)*

```text
docker-compose.yml (Planned):
  ├── frontend   (Nginx serving Vite build, :5173 or :80)
  ├── backend    (Node Express API, :5000) -> depends_on: ai-service
  ├── ai-service (Uvicorn FastAPI, :8000)  -> depends_on: qdrant
  └── qdrant     (Qdrant vector DB, :6333) -> named volume for persistence

External managed services:
  - MongoDB Atlas (stays managed outside Compose)
  - Google Gemini API
  - LangSmith
```

---

## 17. Configuration Map (Variable Names Only)

No secret values are stored or listed here. Sources: `.env.example` files, `backend/src/config/env.js`, `ai-service/app/core/config.py`, and `frontend/src/api/axios.js`.

### `backend/` (`backend/.env.example`, `backend/src/config/env.js`)

| Variable Name | Required? | Purpose |
| --- | --- | --- |
| `PORT` | No (default `5000`) | HTTP port Express listens on |
| `NODE_ENV` | No (default `development`) | Enables `morgan("dev")` and dev error logs |
| `MONGODB_URI` | **Yes** | MongoDB Atlas connection string |
| `JWT_SECRET` | **Yes** | Signing/verifying Bearer JWTs |
| `JWT_EXPIRES_IN` | No (default `7d`) | JWT lifetime |
| `CORS_ORIGIN` | No (default `http://localhost:5173`) | Allowed browser origin for CORS |
| `AI_SERVICE_URL` | No (default `http://localhost:8000`) | Base URL for FastAPI AI service |
| `AI_SERVICE_KEY` | Needed for AI calls | Shared secret sent in `X-Internal-Key` |
| `AI_SERVICE_TIMEOUT_MS` | No (default `120000`) | Axios timeout calling FastAPI (ms) |

### `ai-service/` (`ai-service/.env.example`, `ai-service/app/core/config.py`)

| Variable Name | Required? | Purpose |
| --- | --- | --- |
| `GEMINI_API_KEY` | **Yes** (for generation) | Google GenAI API key |
| `GEMINI_MODEL` | No (code default `gemini-3.8-flash`) | Gemini model name (single source of truth in `config.py`) |
| `AI_SERVICE_KEY` | **Yes** (for HTTP endpoints) | Shared secret matched against `X-Internal-Key` |
| `QDRANT_URL` | No (default `http://localhost:6333`) | Qdrant server URL |
| `QDRANT_API_KEY` | No (default empty / `None`) | Optional Qdrant API key |
| `QDRANT_COLLECTION` | No (default `brand_voice`) | Shared Qdrant collection name |
| `EMBEDDING_MODEL` | No (default `gemini-embedding-2-preview`) | Embedding model name |
| `CHUNK_SIZE` | No (default `1000`) | Text splitter chunk size (characters) |
| `CHUNK_OVERLAP` | No (default `200`) | Text splitter overlap (`< CHUNK_SIZE`) |
| `RAG_TOP_K_POSTS` | No (default `3`) | Max example posts retrieved per platform |
| `RAG_TOP_K_GUIDELINES` | No (default `3`) | Max guideline chunks retrieved |

### `frontend/` (`frontend/.env.example`, `frontend/src/api/axios.js`)

| Variable Name | Required? | Purpose |
| --- | --- | --- |
| `VITE_API_URL` | No (default `http://localhost:5000/api`) | Base URL for backend API calls |

---

## 18. Deployment and Run Guide

### Current Local Run (3 Terminals)

1. **AI Service (`:8000`)**
   ```powershell
   cd ai-service
   .\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
   ```
   Requires `ai-service/.env` copied from `.env.example` with `GEMINI_API_KEY`, `GEMINI_MODEL`, and `AI_SERVICE_KEY`.

2. **Backend (`:5000`)**
   ```powershell
   cd backend
   npm run dev
   ```
   Requires `backend/.env` copied from `.env.example` with `MONGODB_URI`, `JWT_SECRET`, and matching `AI_SERVICE_KEY`.

3. **Frontend (`:5173`)**
   ```powershell
   cd frontend
   npm run dev
   ```
   Requires `frontend/.env` copied from `.env.example` (`VITE_API_URL`).

Optional Phase 1 CLI check (no Express or MongoDB needed):
```powershell
cd ai-service
.\.venv\Scripts\python.exe main.py
```

### Planned Compose & Hosting *(Planned — Phase 6)*

- Local full stack: `docker compose up --build` (runs `frontend`, `backend`, `ai-service`, `qdrant`).
- Hosting target: Managed MongoDB Atlas + container/PaaS hosting for `backend` and `ai-service` + static hosting for `frontend` build (`dist/`), with secrets injected via platform environment variables.

---

## 19. Architecture Styles Used and Rejected

| Style / Pattern | Decision | One-Line Reason |
| --- | --- | --- |
| **3-service separation (React / Node / FastAPI)** | **Used** | Keeps web/auth glue boring in Node and lets Python own AI libraries (Pydantic, Gemini, later LangChain/LangGraph). |
| **REST + JSON over HTTP** | **Used** | Simple, standard, easy to debug and explain in interviews. |
| **Stateless JWT auth** | **Used** | Avoids session store infrastructure (no Redis needed). |
| **Atomic MongoDB `findOneAndUpdate` locks** | **Used** | Prevents duplicate generation/regeneration race conditions without a separate queue. |
| **Shared internal key (`X-Internal-Key`)** | **Used** | Simple service-to-service auth between Node and FastAPI inside a private boundary. |
| **Microservices / Kubernetes / Redis / Task queues** | **Rejected** | Over-engineered for an intermediate portfolio project; synchronous HTTP with atomic locks is sufficient. |
| **Knowledge Graphs / Fine-tuning** | **Rejected** | Out of scope; RAG over brand samples solves voice grounding much more simply. |
| **Redux / React Query / TypeScript / UI kits** | **Rejected** | Keeps the frontend small and readable (`AuthContext` + `useFetch` cover all needs). |
| **Auto-publishing to social platforms** | **Rejected** | Out of scope; Copy button keeps human-in-the-loop control. |

---

## 20. Known Issues, Technical Debt, and Discrepancies

### Known Issues & Technical Debt

1. **Expired token on `/` triggers hard redirect to `/login`** (`frontend/src/api/axios.js:31-36`): If a user has a stale JWT in `localStorage` and opens `/`, `AuthContext` calls `/auth/me`, receives `401`, and the Axios interceptor runs `window.location.href = "/login"` instead of silently clearing the token and staying on `/`.
2. **`avoidWordViolations` not shown in UI**: FastAPI returns `avoidWordViolations` (`routes.py:36-38,59-61`), and Node forwards it (`campaignController.js:169-171`, `postController.js:161-163`), but `CampaignCreate.jsx:64`, `CampaignDetail.jsx:59`, and `PostCard.jsx:83` discard the response body and refetch from MongoDB.
3. **Stale `brand.previousPosts` note resolved in Phase 4**: `brand.previousPosts` and `brand.guidelines` are now ingested into Qdrant via `POST /ingest-brand-data` (`backend/src/services/generationService.js`).
4. **`GeneratedPost.evaluation` unused**: Exists in `GeneratedPost.js` (`default: {}`), reserved for Phase 5 LangGraph evaluator.
5. **Stale `postman/` references in `backend/README.md`** (`backend/README.md:24-26,128-132`): The `backend/postman/` folder was deleted, but the README still documents it.
6. **`GEMINI_MODEL` default aligned**: Both `ai-service/app/core/config.py` and `ai-service/.env.example` now use `gemini-3.8-flash`.
7. **`regeneratePost` Mongoose `ValidationError` maps to `400` instead of `502`**: In `campaignController.js:184-186`, a Mongoose `ValidationError` on `insertMany` is converted to `ApiError(502, ...)`. In `postController.js:141-176`, the catch rolls back the lock and count and rethrows, so `errorHandler.js:24-31` returns `400 Validation failed` instead of `502`.
8. **`authLimiter` also wraps `GET /api/auth/me`**: Mounted on `/api/auth` (`app.js:63`), so normal session-restore refreshes count against the 20 requests / 15 min auth brute-force limit.

### Discrepancies Resolved in Phase 4

| Topic | Previous Doc | Current Code (Verified) |
| --- | --- | --- |
| **`GEMINI_MODEL` default** | `.env.example` had `gemini-2.5-flash` | Aligned to `gemini-3.8-flash` in both `config.py` and `.env.example`. |
| **Post `status` / Approve-Reject** | Said removed | Restored in commit `adb278a` (`pending`, `approved`, `rejected`). |
| **Qdrant collection & `userId`** | Planned `brand_knowledge` with `userId` | Built as `brand_voice` with `brandId` ONLY (no `userId` anywhere in Python or Qdrant). |
| **Un-approve UI** | Not mentioned | Backend supports `pending`, `approved`, `rejected`; `PostCard.jsx` currently renders Approve/Reject buttons only (un-approve UI deferred past Phase 4). |
