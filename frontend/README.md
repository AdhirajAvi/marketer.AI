# BrandForge AI — Frontend (Minimal Phase 2 UI)

Minimal React + Vite + Tailwind CSS frontend connected to the Express backend (`http://localhost:5000/api`).

> **Scope**: Covers authentication, brand management, and campaign drafts. AI post generation connects in Phase 3.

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
- [ ] **Create Campaign (`/campaigns/new`)**: Selects brand, shows character count, shows disabled `"Coming in Phase 3"` button, saves draft, and redirects to `/campaigns/:id`.
- [ ] **Campaign Detail (`/campaigns/:id`)**: Shows title, brand, status (`draft`), blog content, Phase 3 placeholder box, and Delete button.
- [ ] **Logout & 401**: Clicking Logout clears token and redirects to `/`; clearing/corrupting token triggers `401` redirect to `/login`.
