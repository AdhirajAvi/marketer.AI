import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "..", "..");
// Stored inside an already-gitignored directory so we do not modify .gitignore
const STATE_FILE = path.join(
  REPO_ROOT,
  "ai-service",
  "evals",
  "results",
  "rag-ab",
  ".qdrant-failure-state.json"
);

const BACKEND_URL = process.env.BACKEND_URL || "http://localhost:5000";
const AI_SERVICE_URL = process.env.AI_SERVICE_URL || "http://localhost:8000";
const QDRANT_URL = process.env.QDRANT_URL || "http://localhost:6333";
const QDRANT_COLLECTION = process.env.QDRANT_COLLECTION || "brand_voice";

const SYNTHETIC_BLOG_1 =
  "Small process improvements compound over time. Teams that remove duplicate data entry and clarify ownership at each hand-off reduce wait times without launching a disruptive six-month rewrite. Start by measuring one bottleneck, testing a focused checklist for 30 days, and keeping only the steps that hold up under real weekly load.";

const SYNTHETIC_BLOG_2 =
  "Clear written updates preserve live meeting time for real decisions. When a single status document captures what changed, what decision is needed, and the next owner, cross-functional teams spend fewer hours repeating facts in chat threads and more hours shipping reliable work.";

function parsePhase() {
  const idx = process.argv.indexOf("--phase");
  const phase = idx !== -1 ? process.argv[idx + 1] : null;
  if (!["setup", "down", "up", "cleanup"].includes(phase)) {
    console.error(
      "Usage: node backend/scripts/qdrant-failure-test.mjs --phase setup|down|up|cleanup"
    );
    process.exit(1);
  }
  return phase;
}

function loadState() {
  if (!fs.existsSync(STATE_FILE)) {
    throw new Error(`State file not found: ${STATE_FILE}. Run --phase setup first.`);
  }
  return JSON.parse(fs.readFileSync(STATE_FILE, "utf8"));
}

function saveState(state) {
  fs.mkdirSync(path.dirname(STATE_FILE), { recursive: true });
  fs.writeFileSync(STATE_FILE, JSON.stringify(state, null, 2), "utf8");
}

function deleteStateFile() {
  if (fs.existsSync(STATE_FILE)) {
    fs.unlinkSync(STATE_FILE);
  }
}

async function apiRequest(method, urlPath, { token, body } = {}) {
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;

  const started = Date.now();
  const res = await fetch(`${BACKEND_URL}${urlPath}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  const durationMs = Date.now() - started;

  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  return { status: res.status, durationMs, data };
}

async function qdrantCount(brandId, extraMust = []) {
  const must = [{ key: "metadata.brandId", match: { value: String(brandId) } }, ...extraMust];
  const res = await fetch(
    `${QDRANT_URL}/collections/${encodeURIComponent(QDRANT_COLLECTION)}/points/count`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ filter: { must }, exact: true }),
    }
  );
  if (!res.ok) {
    throw new Error(`Qdrant count failed with HTTP ${res.status}`);
  }
  const json = await res.json();
  return json.result?.count ?? 0;
}

async function qdrantScrollSummary(brandId) {
  const res = await fetch(
    `${QDRANT_URL}/collections/${encodeURIComponent(QDRANT_COLLECTION)}/points/scroll`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        filter: {
          must: [{ key: "metadata.brandId", match: { value: String(brandId) } }],
        },
        with_payload: ["metadata.documentType", "metadata.postId", "metadata.campaignId", "metadata.platform"],
        with_vector: false,
        limit: 100,
      }),
    }
  );
  if (!res.ok) {
    throw new Error(`Qdrant scroll failed with HTTP ${res.status}`);
  }
  const json = await res.json();
  const points = json.result?.points || [];
  return points.map((p) => {
    const md = p.payload?.metadata || {};
    return {
      id: p.id,
      documentType: md.documentType ?? null,
      postId: md.postId ?? null,
      campaignId: md.campaignId ?? null,
      platform: md.platform ?? null,
    };
  });
}

async function qdrantDeleteByBrand(brandId) {
  const res = await fetch(
    `${QDRANT_URL}/collections/${encodeURIComponent(QDRANT_COLLECTION)}/points/delete?wait=true`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        filter: {
          must: [{ key: "metadata.brandId", match: { value: String(brandId) } }],
        },
      }),
    }
  );
  if (!res.ok) {
    throw new Error(`Qdrant delete failed with HTTP ${res.status}`);
  }
}

function logStep(label, res, extra = {}) {
  const msg = res.data?.message ?? null;
  const warning = res.data?.warning ?? null;
  const out = {
    step: label,
    status: res.status,
    durationMs: res.durationMs,
    message: msg,
    ...(warning ? { warning } : {}),
    ...extra,
  };
  console.log(JSON.stringify(out));
}

async function phaseSetup() {
  const stamp = Date.now();
  const email = `qdrant-fail-test-${stamp}@example.com`;
  const password = crypto.randomBytes(18).toString("base64url");

  // 1. Register throwaway account
  const reg = await apiRequest("POST", "/api/auth/register", {
    body: { name: "Qdrant Failure Test", email, password },
  });
  if (reg.status !== 201 || !reg.data?.data?.token) {
    throw new Error(`Register failed: HTTP ${reg.status} ${reg.data?.message || ""}`);
  }
  const token = reg.data.data.token;
  logStep("register", reg);

  // 2. Create brand A with guidelines and 2 previous posts
  const brandARes = await apiRequest("POST", "/api/brands", {
    token,
    body: {
      brandName: `QdrantTest-A-${stamp}`,
      description: "Synthetic test brand A for Qdrant outage testing.",
      industry: "Productivity Software",
      targetAudience: "Operations managers and team leads",
      tone: ["Calm", "Clear"],
      writingStyle: "Short declarative sentences without hype.",
      preferredCTA: ["Read the summary", "See the checklist"],
      avoidWords: ["miracle"],
      guidelines: "Write calmly and plainly. State facts without exclamation marks. Prefer concise sentences.",
      previousPosts: [
        {
          platform: "LinkedIn",
          content: "Clear hand-off templates reduce repeated questions between teams. Start with one shared checklist.",
        },
        {
          platform: "X",
          content: "Remove duplicate fields before adding new tools. Simple workflows stay easier to trust.",
        },
      ],
    },
  });
  if (brandARes.status !== 201) {
    throw new Error(`Create brand A failed: HTTP ${brandARes.status} ${brandARes.data?.message || ""}`);
  }
  const brandAId = brandARes.data.data.brand._id;
  logStep("create_brand_A", brandARes, { brandAId });

  // 3. Create 2 campaigns + 1 draft campaign
  const c1Res = await apiRequest("POST", "/api/campaigns", {
    token,
    body: {
      brandId: brandAId,
      title: `QdrantTest Campaign 1 (${stamp})`,
      blogContent: SYNTHETIC_BLOG_1,
    },
  });
  const c2Res = await apiRequest("POST", "/api/campaigns", {
    token,
    body: {
      brandId: brandAId,
      title: `QdrantTest Campaign 2 (${stamp})`,
      blogContent: SYNTHETIC_BLOG_2,
    },
  });
  const cDraftRes = await apiRequest("POST", "/api/campaigns", {
    token,
    body: {
      brandId: brandAId,
      title: `QdrantTest Draft Campaign (${stamp})`,
      blogContent: SYNTHETIC_BLOG_1,
    },
  });
  if (c1Res.status !== 201 || c2Res.status !== 201 || cDraftRes.status !== 201) {
    throw new Error("Failed to create one or more test campaigns.");
  }
  const campaign1Id = c1Res.data.data.campaign._id;
  const campaign2Id = c2Res.data.data.campaign._id;
  const draftCampaignId = cDraftRes.data.data.campaign._id;

  // 4. Generate posts for campaign 1 and campaign 2
  const g1 = await apiRequest("POST", `/api/campaigns/${campaign1Id}/generate`, { token });
  logStep("generate_campaign_1", g1, { postCount: g1.data?.data?.posts?.length ?? 0 });
  if (g1.status !== 200) throw new Error(`Generate campaign 1 failed: HTTP ${g1.status}`);

  const g2 = await apiRequest("POST", `/api/campaigns/${campaign2Id}/generate`, { token });
  logStep("generate_campaign_2", g2, { postCount: g2.data?.data?.posts?.length ?? 0 });
  if (g2.status !== 200) throw new Error(`Generate campaign 2 failed: HTTP ${g2.status}`);

  const c1Posts = g1.data.data.posts;
  const c2Posts = g2.data.data.posts;

  // Approve 2 posts in campaign 1, 1 post in campaign 2
  const c1Approve1 = c1Posts[0]._id;
  const c1Approve2 = c1Posts[1]._id;
  const c1PendingForApproveDown = c1Posts[2]._id;
  const c1PendingForRegenDown = c1Posts[3]._id;
  const c2Approve1 = c2Posts[0]._id;

  for (const [label, pid] of [
    ["approve_c1_post1", c1Approve1],
    ["approve_c1_post2", c1Approve2],
    ["approve_c2_post1", c2Approve1],
  ]) {
    const res = await apiRequest("PATCH", `/api/posts/${pid}/status`, {
      token,
      body: { status: "approved" },
    });
    logStep(label, res);
    if (res.status !== 200) throw new Error(`${label} failed: HTTP ${res.status}`);
  }

  // Confirm points exist in Qdrant
  const totalPoints = await qdrantCount(brandAId);
  const guidelinePoints = await qdrantCount(brandAId, [
    { key: "metadata.documentType", match: { value: "brand_guideline" } },
  ]);
  const prevPostPoints = await qdrantCount(brandAId, [
    { key: "metadata.documentType", match: { value: "previous_post" } },
  ]);
  const approvedPostPoints = await qdrantCount(brandAId, [
    { key: "metadata.documentType", match: { value: "approved_post" } },
  ]);

  console.log(
    JSON.stringify({
      qdrantSetupCounts: {
        brandAId,
        total: totalPoints,
        brand_guideline: guidelinePoints,
        previous_post: prevPostPoints,
        approved_post: approvedPostPoints,
      },
    })
  );

  saveState({
    stamp,
    email,
    token,
    brandAId,
    brandBId: null,
    campaign1Id,
    campaign2Id,
    draftCampaignId,
    posts: {
      c1ApprovedKeepOrEdit: c1Approve1,
      c1ApprovedForReject: c1Approve2,
      c1PendingForApproveDown,
      c1PendingForRegenDown,
      c2ApprovedDeletedWithCampaign: c2Approve1,
    },
  });
  console.log("SETUP COMPLETE. Please run: docker stop qdrant");
}

async function phaseDown() {
  const state = loadState();
  const { token, brandAId, draftCampaignId, campaign2Id, posts } = state;

  // Read baseline for test 2 (hash only, never print post text)
  const beforeRegen = await apiRequest("GET", `/api/posts/${posts.c1PendingForRegenDown}`, { token });
  const beforeRegenHash = crypto
    .createHash("sha256")
    .update(beforeRegen.data?.data?.post?.content || "")
    .digest("hex");
  const beforeRegenCount = beforeRegen.data?.data?.post?.regenerationCount ?? null;

  // 1. Generate draft campaign
  const t1 = await apiRequest("POST", `/api/campaigns/${draftCampaignId}/generate`, { token });
  const t1Readback = await apiRequest("GET", `/api/campaigns/${draftCampaignId}`, { token });
  logStep("1_generate_draft_campaign", t1, {
    readbackStatus: t1Readback.data?.data?.campaign?.status ?? null,
  });

  // 2. Regenerate pending post
  const t2 = await apiRequest("POST", `/api/posts/${posts.c1PendingForRegenDown}/regenerate`, {
    token,
    body: { instruction: "Make it slightly shorter." },
  });
  const afterRegen = await apiRequest("GET", `/api/posts/${posts.c1PendingForRegenDown}`, { token });
  const afterRegenHash = crypto
    .createHash("sha256")
    .update(afterRegen.data?.data?.post?.content || "")
    .digest("hex");
  const afterRegenCount = afterRegen.data?.data?.post?.regenerationCount ?? null;
  logStep("2_regenerate_pending_post", t2, {
    contentUnchanged: beforeRegenHash === afterRegenHash,
    regenerationCountBefore: beforeRegenCount,
    regenerationCountAfter: afterRegenCount,
  });

  // 3. Approve a pending post
  const t3 = await apiRequest("PATCH", `/api/posts/${posts.c1PendingForApproveDown}/status`, {
    token,
    body: { status: "approved" },
  });
  const t3Readback = await apiRequest("GET", `/api/posts/${posts.c1PendingForApproveDown}`, { token });
  logStep("3_approve_pending_post", t3, {
    readbackPostStatus: t3Readback.data?.data?.post?.status ?? null,
  });

  // 4. Edit an approved post
  const editedMarker = `Edited while Qdrant down (${state.stamp}).`;
  const t4 = await apiRequest("PUT", `/api/posts/${posts.c1ApprovedKeepOrEdit}`, {
    token,
    body: { content: editedMarker },
  });
  const t4Readback = await apiRequest("GET", `/api/posts/${posts.c1ApprovedKeepOrEdit}`, { token });
  logStep("4_edit_approved_post", t4, {
    readbackMatchesEdit: t4Readback.data?.data?.post?.content === editedMarker,
    readbackPostStatus: t4Readback.data?.data?.post?.status ?? null,
  });

  // 5. Reject an approved post
  const t5 = await apiRequest("PATCH", `/api/posts/${posts.c1ApprovedForReject}/status`, {
    token,
    body: { status: "rejected" },
  });
  const t5Readback = await apiRequest("GET", `/api/posts/${posts.c1ApprovedForReject}`, { token });
  logStep("5_reject_approved_post", t5, {
    readbackPostStatus: t5Readback.data?.data?.post?.status ?? null,
  });

  // 6. Update brand A's guidelines
  const updatedGuidelines = `Updated guidelines while Qdrant down (${state.stamp}). Keep sentences concise and direct.`;
  const t6 = await apiRequest("PUT", `/api/brands/${brandAId}`, {
    token,
    body: { guidelines: updatedGuidelines },
  });
  const t6Readback = await apiRequest("GET", `/api/brands/${brandAId}`, { token });
  logStep("6_update_brand_A_guidelines", t6, {
    hasWarning: Boolean(t6.data?.warning),
    readbackMatchesGuidelines: t6Readback.data?.data?.brand?.guidelines === updatedGuidelines,
  });

  // 7. Create brand B with guidelines
  const t7 = await apiRequest("POST", "/api/brands", {
    token,
    body: {
      brandName: `QdrantTest-B-${state.stamp}`,
      description: "Synthetic test brand B created while Qdrant was down.",
      industry: "Developer Tools",
      targetAudience: "Backend engineers",
      tone: ["Direct"],
      writingStyle: "Short technical notes.",
      preferredCTA: ["Try the tool"],
      avoidWords: [],
      guidelines: `Initial guidelines for brand B created while Qdrant down (${state.stamp}).`,
      previousPosts: [],
    },
  });
  const brandBId = t7.data?.data?.brand?._id ?? null;
  state.brandBId = brandBId;
  saveState(state);
  let t7ReadbackExists = false;
  if (brandBId) {
    const rb = await apiRequest("GET", `/api/brands/${brandBId}`, { token });
    t7ReadbackExists = rb.status === 200;
  }
  logStep("7_create_brand_B", t7, {
    brandBId,
    hasWarning: Boolean(t7.data?.warning),
    readbackExists: t7ReadbackExists,
  });

  // 8. Delete campaign 2
  const t8 = await apiRequest("DELETE", `/api/campaigns/${campaign2Id}`, { token });
  const t8Readback = await apiRequest("GET", `/api/campaigns/${campaign2Id}`, { token });
  logStep("8_delete_campaign_2", t8, {
    hasWarning: Boolean(t8.data?.warning),
    readbackStatusAfterDelete: t8Readback.status,
  });

  // 9. GET AI service /health
  const started9 = Date.now();
  const hRes = await fetch(`${AI_SERVICE_URL}/health`);
  const hMs = Date.now() - started9;
  const hJson = await hRes.json();
  console.log(
    JSON.stringify({
      step: "9_ai_health",
      status: hRes.status,
      durationMs: hMs,
      body: hJson,
    })
  );

  console.log("DOWN PHASE COMPLETE. Please run: docker start qdrant");
}

async function phaseUp() {
  const state = loadState();
  const { token, brandAId, brandBId, draftCampaignId, posts } = state;

  // 10. Retry the failed campaign
  const t10 = await apiRequest("POST", `/api/campaigns/${draftCampaignId}/generate`, { token });
  const t10Readback = await apiRequest("GET", `/api/campaigns/${draftCampaignId}`, { token });
  logStep("10_retry_failed_campaign", t10, {
    postCount: t10.data?.data?.posts?.length ?? 0,
    readbackStatus: t10Readback.data?.data?.campaign?.status ?? null,
  });

  // 11. Report stale/missing points vs MongoDB
  const brandAPoints = await qdrantScrollSummary(brandAId);
  const brandBCount = brandBId ? await qdrantCount(brandBId) : 0;
  const approvedPostIdsInQdrant = new Set(
    brandAPoints.filter((p) => p.documentType === "approved_post").map((p) => p.postId)
  );
  const report = {
    brandA: {
      totalPoints: brandAPoints.length,
      guidelinePoints: brandAPoints.filter((p) => p.documentType === "brand_guideline").length,
      previousPostPoints: brandAPoints.filter((p) => p.documentType === "previous_post").length,
      approvedPostPoints: brandAPoints.filter((p) => p.documentType === "approved_post").length,
      approvedWhileDown_presentInQdrant: approvedPostIdsInQdrant.has(posts.c1PendingForApproveDown),
      editedWhileDown_presentInQdrant_staleTextNotReindexed: approvedPostIdsInQdrant.has(
        posts.c1ApprovedKeepOrEdit
      ),
      rejectedWhileDown_stillInQdrant: approvedPostIdsInQdrant.has(posts.c1ApprovedForReject),
      deletedCampaign2Post_stillInQdrant: approvedPostIdsInQdrant.has(
        posts.c2ApprovedDeletedWithCampaign
      ),
    },
    brandB: {
      createdWhileDown_totalPoints: brandBCount,
    },
  };
  console.log(JSON.stringify({ step: "11_stale_missing_check", report }));

  // 12. Re-save brand A guidelines with a changed value
  const repairedGuidelines = `Repaired guidelines after Qdrant came back up (${state.stamp}). Keep sentences concise and calm.`;
  const t12 = await apiRequest("PUT", `/api/brands/${brandAId}`, {
    token,
    body: { guidelines: repairedGuidelines },
  });
  const afterBrandAPoints = await qdrantScrollSummary(brandAId);
  logStep("12_resave_brand_A_guidelines", t12, {
    hasWarning: Boolean(t12.data?.warning),
    guidelinePointsAfter: afterBrandAPoints.filter((p) => p.documentType === "brand_guideline").length,
    previousPostPointsAfter: afterBrandAPoints.filter((p) => p.documentType === "previous_post").length,
    approvedPostPointsAfter: afterBrandAPoints.filter((p) => p.documentType === "approved_post").length,
  });
}

async function phaseCleanup() {
  const state = loadState();
  const { token, brandAId, brandBId } = state;

  for (const [label, bid] of [
    ["delete_brand_A", brandAId],
    ["delete_brand_B", brandBId],
  ]) {
    if (!bid) continue;
    const res = await apiRequest("DELETE", `/api/brands/${bid}`, { token });
    logStep(label, res, { brandId: bid, hasWarning: Boolean(res.data?.warning) });
  }

  for (const [label, bid] of [
    ["brandA", brandAId],
    ["brandB", brandBId],
  ]) {
    if (!bid) continue;
    let count = await qdrantCount(bid);
    if (count > 0) {
      await qdrantDeleteByBrand(bid);
      count = await qdrantCount(bid);
    }
    console.log(JSON.stringify({ step: `cleanup_qdrant_${label}`, brandId: bid, remainingPoints: count }));
  }

  deleteStateFile();
  console.log("CLEANUP COMPLETE. State file deleted.");
}

async function main() {
  const phase = parsePhase();
  if (phase === "setup") await phaseSetup();
  else if (phase === "down") await phaseDown();
  else if (phase === "up") await phaseUp();
  else if (phase === "cleanup") await phaseCleanup();
}

main().catch((err) => {
  console.error("ERROR:", err.message);
  process.exit(1);
});
