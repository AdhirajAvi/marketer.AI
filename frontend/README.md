# BrandForge AI — Frontend (Phase 3 UI)

Minimal React + Vite + Tailwind CSS frontend connected to the Express backend (`http://localhost:5000/api`).

> **Scope**: Covers authentication, brand management, campaign creation, AI post generation, platform tabs, inline post editing, approval/rejection, single-post regeneration, and clipboard copy.

---

## Tech Stack

- **React 19** + **Vite**
- **React Router** (`BrowserRouter`, `Routes`, `NavLink`)
- **Axios** (single configured instance with JWT & 401 interceptors)
- **Tailwind CSS v4** (`@tailwindcss/vite`)
- **Lucide React** icons

---

## Setup & Running

1. Ensure the Express backend is running on `http://localhost:5000` with `CORS_ORIGIN=http://localhost:5173`.
2. Install frontend dependencies:
   ```powershell
   cd frontend
   npm install
   ```
3. Configure `.env`:
   ```powershell
   copy .env.example .env
   ```
   (`VITE_API_URL=http://localhost:5000/api`)
4. Start the Vite dev server:
   ```powershell
   npm run dev
   ```
   Open `http://localhost:5173`.

---

## Security Note (`localStorage` JWT)

For simplicity in this learning/intermediate build, the JWT is stored in `localStorage`. In a production app exposed to untrusted third-party scripts, `localStorage` is readable by JavaScript (XSS risk); switching to an `HttpOnly`, `Secure`, `SameSite` cookie set by the Express backend mitigates XSS token theft.

---

## Manual Test Checklist

- [ ] **Home (`/`)**: Shows "BrandForge AI", pitch, "Get Started" (`/register`), "Login" (`/login`), and 3-step row.
- [ ] **Register (`/register`)**: Creating a user redirects to `/dashboard` and updates Navbar with user name + Logout.
- [ ] **Session Restore**: Refreshing `/dashboard` keeps the user logged in (calls `GET /api/auth/me`).
- [ ] **Public-Only Redirect**: Visiting `/`, `/login`, or `/register` while logged in redirects to `/dashboard`.
- [ ] **Create Brand (`/brands/new`)**: Adding tags (`tone`, `preferredCTA`, `avoidWords`) and `previousPosts` saves and redirects to `/dashboard`.
- [ ] **Edit Brand (`/brands/:id/edit`)**: Updates brand fields and redirects to `/dashboard` with fresh data.
- [ ] **Delete Brand**: Shows confirmation warning about cascade-deleting campaigns, deletes brand, and updates both Brands and Campaigns lists.
- [ ] **Create Campaign (`/campaigns/new`)**: Selects brand, shows character count, supports **Save Draft** and **Save & Generate Posts** (spinner + `"This can take up to a minute"`), and redirects to `/campaigns/:id` on both success and generation failure.
- [ ] **Campaign Detail (`/campaigns/:id`)**:
  - `draft` / `failed`: shows **Generate Posts** / **Retry Generation** button and readable `409`/`502`/`503`/`504` errors.
  - `processing`: shows processing message and **Refresh** button.
  - `completed`: shows 10 generated posts in platform tabs (`All`, `LinkedIn`, `Instagram`, `X`, `Facebook`) with per-tab counts.
- [ ] **Post Card Actions**:
  - **Edit**: inline edit of `content`, `hashtags`, and `cta` (`platform` not editable), showing backend validation errors if invalid.
  - **Approve / Reject**: updates status badge (`pending` / `approved` / `rejected`).
  - **Regenerate**: shows `"N attempts left"` (max 3), spins only that card, resets status to `pending`, and disables at `0`.
  - **Copy**: copies post content + hashtags with `"Copied"` feedback.
- [ ] **Two-User Isolation**: User B opening `/campaigns/:id` for User A's campaign sees `404 Campaign not found` (and gets `404` on `/api/campaigns/:id/posts` and `/api/posts/:id`).
- [ ] **Logout & 401**: Clicking Logout clears token and redirects to `/`; clearing/corrupting token triggers `401` redirect to `/login`.
