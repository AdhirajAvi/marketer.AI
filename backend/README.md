# BrandForge AI — Backend (Phase 2)

Node.js + Express + MongoDB Atlas backend for **BrandForge AI**, providing user authentication, brand voice management, and campaign management.

> **Scope**: This is Phase 2 (Backend Only). AI generation (`/generate`), post management (`/posts`), FastAPI integration, Qdrant RAG, LangGraph, and the React frontend are implemented in later phases.

---

## Tech Stack

- **Runtime**: Node.js (ES Modules)
- **Framework**: Express.js
- **Database**: MongoDB Atlas with Mongoose
- **Auth**: JWT (`7d` expiry) + `bcryptjs`
- **Validation**: `express-validator`
- **Security**: `helmet`, `cors`, `express-rate-limit`, `morgan` (dev only)

---

## Folder Structure

```text
backend/
├── postman/
│   ├── BrandForge_AI_Phase2.postman_collection.json
│   └── BrandForge_AI_Local.postman_environment.json
├── src/
│   ├── config/
│   │   ├── db.js
│   │   └── env.js
│   ├── controllers/
│   │   ├── authController.js
│   │   ├── brandController.js
│   │   └── campaignController.js
│   ├── middleware/
│   │   ├── auth.js
│   │   ├── errorHandler.js
│   │   ├── notFound.js
│   │   └── validate.js
│   ├── models/
│   │   ├── Brand.js
│   │   ├── Campaign.js
│   │   ├── GeneratedPost.js
│   │   └── User.js
│   ├── routes/
│   │   ├── authRoutes.js
│   │   ├── brandRoutes.js
│   │   └── campaignRoutes.js
│   ├── utils/
│   │   └── ApiError.js
│   ├── validators/
│   │   ├── authValidators.js
│   │   ├── brandValidators.js
│   │   └── campaignValidators.js
│   ├── app.js
│   └── server.js
├── .env.example
├── package.json
└── README.md
```

---

## Setup & Running

1. Install dependencies:
   ```powershell
   cd backend
   npm install
   ```
2. Configure environment variables:
   ```powershell
   copy .env.example .env
   ```
   Update `MONGODB_URI` (replace `<db_username>` and `<db_password>` with your MongoDB Atlas credentials) and `JWT_SECRET`.
3. Start the development server:
   ```powershell
   npm run dev
   ```
   Verify health at `GET http://localhost:5000/api/health`.

---

## API Endpoints

### Utility
| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | Public | Server & MongoDB connection health |

### Authentication (`/api/auth` — stricter rate limit)
| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/auth/register` | Public | Register a new user and return JWT |
| `POST` | `/api/auth/login` | Public | Authenticate user and return JWT |
| `GET` | `/api/auth/me` | Bearer | Get current authenticated user |

### Brands (`/api/brands`)
| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/brands` | Bearer | Create a brand profile |
| `GET` | `/api/brands` | Bearer | List all brands owned by the user |
| `GET` | `/api/brands/:id` | Bearer | Get a single brand by ID |
| `PUT` | `/api/brands/:id` | Bearer | Update whitelisted brand fields |
| `DELETE` | `/api/brands/:id` | Bearer | Delete a brand (cascades to campaigns & posts) |

### Campaigns (`/api/campaigns`)
| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/campaigns` | Bearer | Create a campaign (verifies brand ownership) |
| `GET` | `/api/campaigns` | Bearer | List all campaigns owned by the user |
| `GET` | `/api/campaigns/:id` | Bearer | Get a single campaign by ID |
| `DELETE` | `/api/campaigns/:id` | Bearer | Delete a campaign (cascades to posts) |

---

## Key Architecture & Security Decisions

- **Strict User Isolation**: `userId` is always read from the verified JWT (`req.user._id`), never from `req.body`. Every brand and campaign query filters by `userId`.
- **`404` Instead of `403` for Unowned Resources**: Returning `404` when a resource doesn't exist or belongs to another user prevents leaking whether a resource ID exists in the database.
- **No Mass Assignment**: `brandController.js` whitelists updatable fields on `PUT /api/brands/:id`, and `campaignController.js` sets `userId` and `status` server-side.
- **Generic Login Error**: Wrong email and wrong password both return `401 "Invalid email or password"` to prevent account enumeration.
- **Cascade Deletion (Brand → Campaigns → GeneratedPosts)**:
  MongoDB does not enforce foreign-key cascade deletes automatically. Deleting a `Brand` explicitly deletes its associated `Campaign` and `GeneratedPost` documents (and deleting a `Campaign` deletes its `GeneratedPost` documents). This prevents orphaned records in MongoDB, avoids broken `brandId`/`campaignId` references in the dashboard, and ensures all brand-specific content is cleanly removed when a user deletes a brand.

---

## Testing with Postman

Import both files from `backend/postman/` into Postman:
1. `BrandForge_AI_Phase2.postman_collection.json`
2. `BrandForge_AI_Local.postman_environment.json`

Select the **BrandForge AI - Local** environment and run requests in order—the `Register` and `Create` requests automatically store `token`, `tokenUser2`, `brandId`, and `campaignId` in environment variables for subsequent requests and failure-case tests.
