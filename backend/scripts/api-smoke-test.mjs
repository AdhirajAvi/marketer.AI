/**
 * Stop 6: Node backend API smoke & isolation test script.
 *
 * Uses built-in fetch + node:assert/strict (zero new libraries).
 * Registers two throwaway accounts, creates synthetic "eval-" brand/campaign data,
 * asserts auth/validation/isolation/status/limits, and cleans up brands/campaigns.
 *
 * Usage:
 *   node backend/scripts/api-smoke-test.mjs            # No LLM calls (auth, 400, 404)
 *   node backend/scripts/api-smoke-test.mjs --with-llm # Includes live generate (409), approve/reject, regen limit (429)
 *
 * Requires running backend + MongoDB Atlas. --with-llm also requires FastAPI + Gemini (+ Qdrant for RAG).
 * Live LLM call count with --with-llm:
 *   - 1 call to POST /api/campaigns/:id/generate (1 generation)
 *   - 4 calls to POST /api/posts/:id/regenerate (3 succeed, 4th returns 429 before LLM)
 *   Total = 4 Gemini generation calls (+ embedding calls if Qdrant is up).
 */

import assert from "node:assert/strict";
import crypto from "node:crypto";

const BACKEND_URL = process.env.BACKEND_URL || "http://localhost:5000";
const WITH_LLM = process.argv.includes("--with-llm");
const INVALID_ID = "not-a-valid-object-id";

const SYNTHETIC_BLOG =
  "Teams lose time in messy hand-offs between roles. Standardizing a short checklist with what changed, what decision is needed, and the next owner keeps work moving without adding more status meetings.";

async function api(method, urlPath, { token, body } = {}) {
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;

  const res = await fetch(`${BACKEND_URL}${urlPath}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  return { status: res.status, data };
}

function record(results, name, fn) {
  return fn()
    .then(() => {
      console.log(`PASS  ${name}`);
      results.push({ name, ok: true });
    })
    .catch((err) => {
      console.error(`FAIL  ${name}: ${err.message}`);
      results.push({ name, ok: false, error: err.message });
    });
}

async function registerThrowaway(prefix) {
  const tag = crypto.randomBytes(4).toString("hex");
  const email = `eval-${prefix}-${tag}@example.com`;
  const password = `EvalPass!${tag}`;
  const res = await api("POST", "/api/auth/register", {
    body: { name: `Eval ${prefix}`, email, password },
  });
  assert.equal(res.status, 201, `Register ${prefix} returned ${res.status}`);
  assert.ok(res.data?.data?.token, `Register ${prefix} missing token`);
  return { email, token: res.data.data.token };
}

async function main() {
  console.log(`Backend: ${BACKEND_URL} | with-llm: ${WITH_LLM}`);
  const results = [];
  let userA = null;
  let userB = null;
  let brandAId = null;
  let campaignAId = null;
  let postAId = null;

  try {
    // 1. No token -> 401
    await record(results, "No token -> 401 on brands", async () => {
      const r = await api("GET", "/api/brands");
      assert.equal(r.status, 401);
    });
    await record(results, "No token -> 401 on campaigns", async () => {
      const r = await api("GET", "/api/campaigns");
      assert.equal(r.status, 401);
    });
    await record(results, "No token -> 401 on posts", async () => {
      const r = await api("GET", `/api/posts/${INVALID_ID}`);
      assert.equal(r.status, 401);
    });

    // Register throwaway accounts
    userA = await registerThrowaway("usera");
    userB = await registerThrowaway("userb");

    // 2. Invalid ObjectIds -> 400
    await record(results, "Invalid brand ID -> 400", async () => {
      const r = await api("GET", `/api/brands/${INVALID_ID}`, { token: userA.token });
      assert.equal(r.status, 400);
    });
    await record(results, "Invalid campaign ID -> 400", async () => {
      const r = await api("GET", `/api/campaigns/${INVALID_ID}`, { token: userA.token });
      assert.equal(r.status, 400);
    });
    await record(results, "Invalid post ID -> 400", async () => {
      const r = await api("GET", `/api/posts/${INVALID_ID}`, { token: userA.token });
      assert.equal(r.status, 400);
    });

    // Setup synthetic brand & campaign for User A
    const brandRes = await api("POST", "/api/brands", {
      token: userA.token,
      body: {
        brandName: "eval-smoke-brand",
        description: "Synthetic brand for API smoke testing.",
        industry: "Software",
        targetAudience: "Small product teams",
        tone: ["Clear", "Helpful"],
        writingStyle: "Short direct sentences",
        preferredCTA: ["Read the brief"],
        avoidWords: ["synergy"],
        guidelines: "Stay concrete and faithful to the blog.",
      },
    });
    assert.equal(brandRes.status, 201, `Create brand returned ${brandRes.status}`);
    brandAId = brandRes.data.data.brand._id;

    const campRes = await api("POST", "/api/campaigns", {
      token: userA.token,
      body: {
        brandId: brandAId,
        title: "eval-smoke-campaign",
        blogContent: SYNTHETIC_BLOG,
      },
    });
    assert.equal(campRes.status, 201, `Create campaign returned ${campRes.status}`);
    campaignAId = campRes.data.data.campaign._id;

    // 3. Cross-user isolation -> 404
    await record(results, "User B cannot access User A brand -> 404", async () => {
      const r = await api("GET", `/api/brands/${brandAId}`, { token: userB.token });
      assert.equal(r.status, 404);
    });
    await record(results, "User B cannot access User A campaign -> 404", async () => {
      const r = await api("GET", `/api/campaigns/${campaignAId}`, { token: userB.token });
      assert.equal(r.status, 404);
    });
    await record(results, "User B cannot access User A campaign posts -> 404", async () => {
      const r = await api("GET", `/api/campaigns/${campaignAId}/posts`, { token: userB.token });
      assert.equal(r.status, 404);
    });

    if (WITH_LLM) {
      // 4. Generate posts + duplicate generate -> 409
      await record(results, "Generate campaign posts -> 200 (10 posts)", async () => {
        const r = await api("POST", `/api/campaigns/${campaignAId}/generate`, {
          token: userA.token,
        });
        assert.equal(r.status, 200);
        const posts = r.data?.data?.posts || [];
        assert.equal(posts.length, 10);
        postAId = posts[0]._id;
      });

      await record(results, "Duplicate generate -> 409", async () => {
        const r = await api("POST", `/api/campaigns/${campaignAId}/generate`, {
          token: userA.token,
        });
        assert.equal(r.status, 409);
      });

      if (postAId) {
        await record(results, "User B cannot access User A post -> 404", async () => {
          const r = await api("GET", `/api/posts/${postAId}`, { token: userB.token });
          assert.equal(r.status, 404);
        });

        // 5. Approve / Reject
        await record(results, "Approve post -> 200 (status=approved)", async () => {
          const r = await api("PATCH", `/api/posts/${postAId}/status`, {
            token: userA.token,
            body: { status: "approved" },
          });
          assert.equal(r.status, 200);
          assert.equal(r.data?.data?.post?.status, "approved");
        });

        await record(results, "Reject post -> 200 (status=rejected)", async () => {
          const r = await api("PATCH", `/api/posts/${postAId}/status`, {
            token: userA.token,
            body: { status: "rejected" },
          });
          assert.equal(r.status, 200);
          assert.equal(r.data?.data?.post?.status, "rejected");
        });

        // 6. Regeneration limit (MAX_REGENERATIONS = 3 -> 4th returns 429)
        for (let i = 1; i <= 3; i++) {
          await record(results, `Regenerate ${i}/3 -> 200`, async () => {
            const r = await api("POST", `/api/posts/${postAId}/regenerate`, {
              token: userA.token,
              body: { instruction: `Variation ${i}` },
            });
            assert.equal(r.status, 200);
          });
        }

        await record(results, "Regenerate 4th attempt -> 429", async () => {
          const r = await api("POST", `/api/posts/${postAId}/regenerate`, {
            token: userA.token,
            body: { instruction: "Should be blocked" },
          });
          assert.equal(r.status, 429);
        });
      }
    } else {
      console.log(
        "SKIP  Live-LLM checks (generate 200, duplicate 409, cross-user post 404, approve/reject, regen limit 429). Re-run with --with-llm after approval."
      );
    }
  } finally {
    // Cleanup synthetic campaign and brand
    if (userA && campaignAId) {
      await api("DELETE", `/api/campaigns/${campaignAId}`, { token: userA.token }).catch(() => {});
    }
    if (userA && brandAId) {
      await api("DELETE", `/api/brands/${brandAId}`, { token: userA.token }).catch(() => {});
    }
    if (userA || userB) {
      console.log(
        "NOTE  No DELETE /api/auth/me endpoint exists; throwaway eval accounts remain in DB:",
        [userA?.email, userB?.email].filter(Boolean)
      );
    }
  }

  const failed = results.filter((r) => !r.ok);
  console.log(`\nDone: ${results.length - failed.length}/${results.length} passed.`);
  if (failed.length > 0) process.exit(1);
}

main().catch((err) => {
  console.error("Fatal error:", err);
  process.exit(1);
});
