"""Stop 2: Retrieval evaluation for BrandForge AI RAG (embedding calls only).

Uses 2 synthetic eval brands ("eval-ret-brand-a", "eval-ret-brand-b"),
20 LinkedIn + 20 X previous posts per brand across 5 distinct topics (4 posts/topic),
1 guideline per brand, and 8 blog queries per brand (4 relevant posts per query/platform).

Usage:
  python evals/retrieval_eval.py --show-labels   # no API calls
  python evals/retrieval_eval.py --run           # ingests, evaluates, cleans up eval-ret-*
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path
from typing import Any

AI_SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(AI_SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(AI_SERVICE_ROOT))

from app.core.config import get_qdrant_collection, get_rag_top_k_posts
from app.rag.embeddings import QUERY_TASK_TYPE, get_embeddings
from app.rag.ingestion import (
    DOC_TYPE_APPROVED_POST,
    DOC_TYPE_PREVIOUS_POST,
    delete_brand_data,
    ingest_brand_data,
)
from app.rag.retrieval import _build_query_text
from app.rag.vector_store import (
    METADATA_PAYLOAD_KEY,
    build_brand_filter,
    get_qdrant_client,
)
from app.schemas.rag import PreviousPostInput
from langchain_qdrant import QdrantVectorStore

RESULTS_DIR = Path(__file__).resolve().parent / "results" / "rag-ab"
EVAL_BRAND_IDS = ("eval-ret-brand-a", "eval-ret-brand-b")
PLATFORMS = ("LinkedIn", "X")


# ---------------------------------------------------------------------------
# Retrieval Metrics (plain Python, no external eval frameworks)
# ---------------------------------------------------------------------------

def recall_at_k(ranked_ids: list[str], relevant_ids: set[str], k: int = 5) -> float:
    """Recall@k: fraction of all relevant items that appear in the top k results.

    Formula: |ranked_ids[:k] ∩ relevant_ids| / |relevant_ids|
    Returns 0.0 if relevant_ids is empty or k <= 0.
    """
    if not relevant_ids or k <= 0:
        return 0.0
    hits = len(set(ranked_ids[:k]) & relevant_ids)
    return hits / len(relevant_ids)


def reciprocal_rank(ranked_ids: list[str], relevant_ids: set[str]) -> float:
    """Reciprocal Rank (RR) for one query; MRR is the mean of RR across queries.

    Formula: 1 / rank_of_first_relevant_item (1-indexed), or 0.0 if none is found.
    """
    if not relevant_ids:
        return 0.0
    for rank, item_id in enumerate(ranked_ids, start=1):
        if item_id in relevant_ids:
            return 1.0 / rank
    return 0.0


def context_precision_at_k(ranked_ids: list[str], relevant_ids: set[str], k: int = 5) -> float:
    """Context Precision@k (rank-weighted): rewards relevant items ranked higher.

    Formula: (sum over i=1..k of [Precision@i * rel(i)]) / min(|relevant_ids|, k)
    where rel(i) is 1 if ranked_ids[i-1] is relevant else 0, and
    Precision@i = (# relevant in ranked_ids[:i]) / i.
    Returns 0.0 if no relevant item exists or k <= 0.
    """
    if not relevant_ids or k <= 0:
        return 0.0
    top_k = ranked_ids[:k]
    running_hits = 0
    precision_sum = 0.0
    for rank, item_id in enumerate(top_k, start=1):
        if item_id in relevant_ids:
            running_hits += 1
            precision_sum += running_hits / rank
    denom = min(len(relevant_ids), k)
    return precision_sum / denom if denom > 0 else 0.0


def context_recall(ranked_ids: list[str], relevant_ids: set[str], k: int) -> float:
    """Context Recall at the app's real retrieval top-k.

    Measures what fraction of labeled relevant items are actually handed to the
    generator when retrieving k posts: same definition as Recall@k with k=RAG_TOP_K_POSTS.
    """
    return recall_at_k(ranked_ids, relevant_ids, k=k)


def random_baseline_metrics(
    pool_ids: list[str],
    relevant_ids: set[str],
    *,
    real_top_k: int,
    trials: int = 1000,
    seed: int = 42,
) -> dict[str, float]:
    """Estimate random-ranking baseline averages over `trials` seeded shuffles."""
    rng = random.Random(seed)
    r5 = mrr = cp5 = cr = 0.0
    pool = list(pool_ids)
    for _ in range(trials):
        rng.shuffle(pool)
        r5 += recall_at_k(pool, relevant_ids, k=5)
        mrr += reciprocal_rank(pool[:5], relevant_ids)
        cp5 += context_precision_at_k(pool, relevant_ids, k=5)
        cr += context_recall(pool, relevant_ids, k=real_top_k)
    return {
        "recall_at_5": r5 / trials,
        "mrr_at_5": mrr / trials,
        "context_precision_at_5": cp5 / trials,
        "context_recall_at_top_k": cr / trials,
    }


# ---------------------------------------------------------------------------
# Synthetic Dataset (2 brands × 20 LinkedIn + 20 X posts across 5 topics)
# ---------------------------------------------------------------------------

def _make_posts(brand_tag: str, platform: str, topics: dict[str, list[str]]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    idx = 1
    p_tag = "li" if platform == "LinkedIn" else "x"
    for topic, contents in topics.items():
        for content in contents:
            rows.append(
                {
                    "id": f"{brand_tag}-{p_tag}-{idx:02d}",
                    "platform": platform,
                    "topic": topic,
                    "content": content,
                }
            )
            idx += 1
    return rows


BRAND_A_TOPICS_LI = {
    "intake": [
        "Fragmented patient intake forms force front-desk teams to enter the same allergy and insurance lines twice before a visit begins.",
        "Standardized digital intake packets let nurses verify demographics in under two minutes without retyping clipboard scans.",
        "Removing optional intake checkboxes helps patients finish pre-visit forms calmly and lowers lobby check-in queues.",
        "When clinics unify intake fields across departments, triage staff stop hunting for missing referral numbers.",
    ],
    "handoffs": [
        "Shift-change delays shrink when outgoing and incoming nurses review the exact same structured task order.",
        "A concise SBAR handoff summary keeps critical observations visible without forcing teams into longer corridor briefings.",
        "Pending lab items linger overnight when handoff notes hide follow-up owners inside free-text paragraphs.",
        "Consistent handoff templates help weekend clinicians step into ongoing care plans with shared context.",
    ],
    "audits": [
        "Audit readiness comes from daily timestamped records rather than frantic quarterly spreadsheet reconciliations.",
        "Structured clinical fields let compliance reviewers verify sign-offs quickly without chasing missing signatures.",
        "Routine documentation spot-checks surface incomplete discharge codes weeks before an accreditation visit.",
        "Clear revision histories protect clinic teams by showing exactly when an observation was entered and updated.",
    ],
    "onboarding": [
        "New clinicians ramp faster when the charting template library shows concise examples of expected note structure.",
        "Onboarding cohorts struggle less with EHR shorthand when clinic managers standardize abbreviations on day one.",
        "Pairing new nurses with a single checklist for common visit notes trims early review edits in half.",
        "Consistent note layouts let traveling staff document accurately during their first week at a regional site.",
    ],
    "referrals": [
        "Specialist referrals stall when primary care summaries omit recent imaging dates or current medication lists.",
        "A uniform referral brief cuts back-and-forth phone calls between referring clinics and receiving schedulers.",
        "Patients experience calmer specialist transitions when referral packets highlight the core clinical question upfront.",
        "Tracking referral acceptance timestamps helps administrators spot bottlenecks with external imaging centers.",
    ],
}

BRAND_A_TOPICS_X = {
    "intake": [
        "Duplicate intake fields slow check-in before a clinician even sees the patient. #HealthOps",
        "Trim unused checkboxes from pre-visit intake forms to shorten lobby queues. #ClinicOps",
        "Shared intake templates stop front-desk staff from retyping insurance details twice. #HealthcareIT",
        "Verify allergies once at intake and carry them cleanly into triage. #PatientFlow",
    ],
    "handoffs": [
        "Structured shift handoffs keep pending tasks visible overnight. #ClinicalOps",
        "Free-text paragraphs bury urgent follow-up owners during nurse handoffs. #HealthOps",
        "Review the same ordered summary at every shift change to reduce missed steps. #CareTeams",
        "Clear handoff notes shorten corridor briefings without losing clinical context. #NursingOps",
    ],
    "audits": [
        "Audit readiness is built on daily timestamps, not quarterly spreadsheet sprints. #Compliance",
        "Structured fields make accreditation chart reviews calm and verifiable. #HealthIT",
        "Spot-check discharge codes monthly to catch gaps well before an audit. #ClinicAdmin",
        "Clean revision histories show who updated a clinical record and when. #HealthOps",
    ],
    "onboarding": [
        "Consistent note templates help new clinicians chart accurately on day one. #MedicalAdmin",
        "Standard abbreviations reduce confusion during nurse onboarding weeks. #ClinicOps",
        "A short charting checklist cuts review revisions for newly hired staff. #HealthOps",
        "Traveling clinicians adapt faster when every department uses the same note layout. #HealthcareIT",
    ],
    "referrals": [
        "Complete referral summaries cut back-and-forth scheduling calls. #CareCoordination",
        "Include imaging dates and medication lists upfront in every specialist referral. #ClinicOps",
        "State the core clinical question on line one of each referral packet. #HealthOps",
        "Track referral acceptance timestamps to find external scheduling delays. #MedicalAdmin",
    ],
}

BRAND_B_TOPICS_LI = {
    "previews": [
        "Still waiting 12 minutes for a staging branch just to inspect one button color? Spin up an instant preview URL from your terminal instead.",
        "Hot take: half of broken Friday demos are wrong-branch deploys. Per-PR preview links turn review panic into a two-minute check.",
        "Stop pasting localhost screenshots in Slack threads. Send a live preview link your designer can click and test right now.",
        "Fast preview environments let indie builders test risky UI tweaks without fighting a shared staging queue.",
    ],
    "ci_speed": [
        "Ever push a one-line tweak, wait for CI, grab coffee, and forget what changed? Shorter pipelines keep devs in flow.",
        "Caching dependencies shaved four minutes off our build loop and cut context-switching during afternoon PR reviews.",
        "When test suites run in 40 seconds instead of 10 minutes, engineers open smaller PRs and catch bugs sooner.",
        "Slow CI quietly kills curiosity. Trim the sluggish steps before adding more gates to your main branch.",
    ],
    "yaml": [
        "Your side project deserves shipping energy, not YAML therapy. Keep deploy config down to one readable file.",
        "Debugging nested indentation at midnight shouldn't be part of launching a weekend MVP. Favor sensible defaults.",
        "Deleting 200 lines of boilerplate CI YAML made onboarding our newest full-stack hire painless on day one.",
        "Treat deploy configuration like product code: tiny, boring, and easy to read six months later.",
    ],
    "pr_size": [
        "Tiny PRs get reviewed in 15 minutes; 900-line PRs sit untouched until Friday afternoon. Split changes early.",
        "Draft PRs with clear before-and-after notes save reviewers from guessing which files actually matter.",
        "Ship the schema tweak separately from the UI polish so rollbacks stay boring and painless.",
        "Small daily merges beat heroic end-of-sprint mega-branches every single time.",
    ],
    "rollbacks": [
        "Nothing builds confidence for shipping on Thursday like a one-command rollback when metrics spike.",
        "Feature flags let you turn off a noisy experiment in seconds without waiting for a hotfix rebuild.",
        "Test your rollback path during quiet hours so nobody learns the command during an actual incident.",
        "Immutable build artifacts turn scary production reverts into a quick pointer flip.",
    ],
}

BRAND_B_TOPICS_X = {
    "previews": [
        "Stop sharing localhost screenshots in Slack. Send a live preview link instead. #DevTools",
        "Per-PR preview URLs kill the 'works on my machine' demo panic. #WebDev",
        "One CLI command -> shareable preview link before your coffee cools. #IndieDev",
        "Shared staging queues are bottlenecks; ephemeral previews keep shipping fun. #ShipFast",
    ],
    "ci_speed": [
        "Slow CI makes devs batch giant risky PRs. Keep feedback loops under a minute. #DevEx",
        "Cache your build deps and watch afternoon context-switching vanish. #DevTools",
        "If CI takes longer than making coffee, it's time to trim the pipeline. #Coding",
        "Fast test runs mean bolder experiments and tinier merges. #StartupDev",
    ],
    "yaml": [
        "Life's too short to debug staging YAML indentation at 11pm. #DevTools",
        "Good deploy config fits on one screen without scrolling. #IndieHacker",
        "Deleted 150 lines of boilerplate YAML today and nothing broke. #WebDev",
        "Sensible defaults beat copy-pasting five-year-old pipeline templates. #DevEx",
    ],
    "pr_size": [
        "A 40-line PR gets reviewed now. A 900-line PR gets 'lgtm' on Friday. #Coding",
        "Split refactors from feature changes so reviews stay sharp. #WebDev",
        "Small PRs make rollbacks boring—and boring rollbacks are the goal. #ShipFast",
        "Tiny daily merges beat end-of-sprint mega-branches every time. #DevLife",
    ],
    "rollbacks": [
        "One-command rollbacks turn scary deploys into calm Thursdays. #DevOps",
        "Practice reverting a build before an outage teaches you the flags. #DevEx",
        "Feature flags let you pause a broken rollout without rebuilding. #StartupDev",
        "Immutable artifacts make production rollbacks a quick pointer flip. #DevTools",
    ],
}

BRAND_A_QUERIES = [
    ("a-q1", "intake", "Cutting Check-In Delays With Cleaner Patient Intake", "Outpatient clinics lose minutes at every front desk when intake forms ask for duplicate insurance and allergy details. Standardizing digital pre-visit fields reduces retyping and keeps lobby check-in queues moving."),
    ("a-q2", "intake", "Why Pre-Visit Forms Should Drop Unused Fields", "Patients rush through bloated clipboard packets while staff scan pages into the chart. Removing optional fields helps triage nurses verify critical demographics cleanly before the rooming call."),
    ("a-q3", "handoffs", "Calmer Shift Changes Through Structured Nurse Handoffs", "Incoming clinical teams miss pending tasks when overnight notes hide owners inside long paragraphs. Using a uniform SBAR handoff checklist keeps follow-up labs visible across shifts."),
    ("a-q4", "handoffs", "Reducing Corridor Briefings Without Losing Context", "Weekend clinicians spend too long reconstructing Friday care plans. A shared, ordered handoff summary aligns outgoing and incoming teams on urgent observations in minutes."),
    ("a-q5", "audits", "Building Audit Readiness Into Daily Charting", "Accreditation reviews become stressful when clinics rely on last-minute spreadsheet audits. Timestamped structured records and monthly discharge spot-checks keep documentation verifiable year-round."),
    ("a-q6", "audits", "Why Revision Histories Matter for Compliance", "Clear audit trails show exactly when clinical fields were entered, corrected, and signed off. Compliance teams finish reviews faster when documentation stays structured."),
    ("a-q7", "onboarding", "Helping New Clinicians Chart Consistently on Day One", "Newly hired nurses and traveling staff face steep friction when each unit uses private shorthand. A concise template library and shared abbreviations cut early chart revision cycles."),
    ("a-q8", "referrals", "Closing the Loop on Specialist Referrals", "External referrals stall whenever packets omit imaging dates, medication lists, or the core clinical question. Uniform referral briefs reduce scheduling phone calls for patients and staff."),
]

BRAND_B_QUERIES = [
    ("b-q1", "previews", "Replacing Shared Staging With Ephemeral Preview URLs", "Product teams waste hours waiting in a shared staging queue just to verify one CSS tweak. Spinning up an instant per-PR preview link from the CLI lets designers click real builds immediately."),
    ("b-q2", "previews", "No More Localhost Screenshots in Slack", "Friday demos break when reviewers look at the wrong branch or static screenshots. Shareable live preview environments catch UI bugs before you merge to main."),
    ("b-q3", "ci_speed", "Keeping CI Feedback Loops Under a Minute", "Slow build pipelines encourage giant PRs and constant context-switching. Caching dependencies and cutting redundant checks keeps full-stack developers in flow."),
    ("b-q4", "ci_speed", "Why Fast Tests Make Engineers Ship Smarter", "When a test suite takes ten minutes, teams hesitate to experiment or push small fixes. Shaving minutes off CI leads to faster reviews and safer daily merges."),
    ("b-q5", "yaml", "Escaping Boilerplate Deploy YAML", "Indie builders lose weekend momentum fighting brittle pipeline indentation. Favoring sensible defaults and one-screen config files keeps deployment boring and readable."),
    ("b-q6", "pr_size", "The Case for 40-Line Pull Requests", "Oversized pull requests linger in review queues and hide risky regressions. Splitting refactors from UI polish helps teammates give sharp feedback fast."),
    ("b-q7", "pr_size", "Shipping Small Daily Merges Instead of Mega-Branches", "Heroic end-of-sprint branches create painful merge conflicts. Draft PRs with clear notes and small daily merges make rollbacks straightforward."),
    ("b-q8", "rollbacks", "Making Production Rollbacks Boring", "Confidence to deploy frequently comes from knowing you can revert instantly. Immutable build artifacts, feature flags, and practiced one-command rollbacks keep incidents short."),
]

DATASET: list[dict[str, Any]] = [
    {
        "brand_id": "eval-ret-brand-a",
        "guidelines": "Calm, clinical, factual register. Zero emojis or exclamation marks. Short declarative sentences.",
        "posts": _make_posts("a", "LinkedIn", BRAND_A_TOPICS_LI) + _make_posts("a", "X", BRAND_A_TOPICS_X),
        "queries": [
            {"id": qid, "topic": topic, "title": title, "content": content}
            for qid, topic, title, content in BRAND_A_QUERIES
        ],
    },
    {
        "brand_id": "eval-ret-brand-b",
        "guidelines": "Friendly, punchy developer voice. Short lines, casual contractions, light emojis where natural.",
        "posts": _make_posts("b", "LinkedIn", BRAND_B_TOPICS_LI) + _make_posts("b", "X", BRAND_B_TOPICS_X),
        "queries": [
            {"id": qid, "topic": topic, "title": title, "content": content}
            for qid, topic, title, content in BRAND_B_QUERIES
        ],
    },
]


def _relevant_ids(brand: dict[str, Any], topic: str, platform: str) -> set[str]:
    return {
        p["id"]
        for p in brand["posts"]
        if p["platform"] == platform and p["topic"] == topic
    }


def show_labels() -> None:
    print("=== RETRIEVAL EVAL DATASET & LABELS (NO API CALLS) ===")
    total_posts = 0
    total_queries = 0
    for brand in DATASET:
        li_count = sum(1 for p in brand["posts"] if p["platform"] == "LinkedIn")
        x_count = sum(1 for p in brand["posts"] if p["platform"] == "X")
        total_posts += len(brand["posts"])
        total_queries += len(brand["queries"])
        print(f"\nBrand: {brand['brand_id']} (LinkedIn={li_count}, X={x_count}, Guidelines=1)")
        for q in brand["queries"]:
            rel_li = sorted(_relevant_ids(brand, q["topic"], "LinkedIn"))
            rel_x = sorted(_relevant_ids(brand, q["topic"], "X"))
            print(f"  {q['id']} [{q['topic']}] \"{q['title']}\"")
            print(f"    LinkedIn relevant (4): {rel_li}")
            print(f"    X        relevant (4): {rel_x}")
    print(f"\nPlanned API calls for --run:")
    print(f"  Gemini generation calls: 0")
    print(f"  Embedding calls: {total_posts + len(DATASET)} ingest + {total_queries} query embeds = {total_posts + len(DATASET) + total_queries}")


def run_eval() -> None:
    client = get_qdrant_client()
    collection_name = get_qdrant_collection()
    real_top_k = get_rag_top_k_posts()

    content_to_id: dict[str, tuple[str, str]] = {}
    for brand in DATASET:
        for p in brand["posts"]:
            content_to_id[p["content"].strip()] = (brand["brand_id"], p["id"])

    try:
        # 1. Ingest both eval brands cleanly
        for brand in DATASET:
            bid = brand["brand_id"]
            delete_brand_data(bid, client=client, collection_name=collection_name)
            prev_inputs = [
                PreviousPostInput(platform=p["platform"], content=p["content"])
                for p in brand["posts"]
            ]
            g_cnt, p_cnt = ingest_brand_data(
                brand_id=bid,
                guidelines=brand["guidelines"],
                previous_posts=prev_inputs,
                client=client,
                collection_name=collection_name,
            )
            print(f"Ingested {bid}: guidelines={g_cnt}, posts={p_cnt}")
            print("Waiting 62s between brands to stay under 100 embed req/min Free Tier limit...")
            time.sleep(62)

        # 2. Embed each query ONCE per brand using the app's real _build_query_text(),
        #    then search both LinkedIn and X using the app's real build_brand_filter().
        embed_model = get_embeddings(task_type=QUERY_TASK_TYPE)
        vector_store = QdrantVectorStore(
            client=client,
            collection_name=collection_name,
            embedding=embed_model,
            metadata_payload_key=METADATA_PAYLOAD_KEY,
        )

        all_results: list[dict[str, Any]] = []
        cross_brand_hits = 0

        for brand in DATASET:
            bid = brand["brand_id"]
            for q in brand["queries"]:
                query_text = _build_query_text(q["title"], q["content"])
                query_vec = None
                for attempt in range(3):
                    try:
                        query_vec = embed_model.embed_query(query_text)
                        break
                    except Exception as exc:
                        if "429" in str(exc) and attempt < 2:
                            delay = 20 * (attempt + 1)
                            print(f"429 on {q['id']}, retrying in {delay}s...")
                            time.sleep(delay)
                            continue
                        raise
                assert query_vec is not None
                time.sleep(1.0)

                for platform in PLATFORMS:
                    flt = build_brand_filter(
                        bid,
                        document_types=[DOC_TYPE_PREVIOUS_POST, DOC_TYPE_APPROVED_POST],
                        platform=platform,
                    )
                    docs = vector_store.similarity_search_by_vector(
                        embedding=query_vec,
                        k=5,
                        filter=flt,
                    )
                    ranked_ids: list[str] = []
                    for doc in docs:
                        owner_bid, pid = content_to_id.get(doc.page_content.strip(), ("UNKNOWN", "UNKNOWN"))
                        if owner_bid != bid:
                            cross_brand_hits += 1
                        ranked_ids.append(pid)

                    rel = _relevant_ids(brand, q["topic"], platform)
                    pool_ids = [p["id"] for p in brand["posts"] if p["platform"] == platform]
                    baseline = random_baseline_metrics(pool_ids, rel, real_top_k=real_top_k)

                    row = {
                        "brand_id": bid,
                        "platform": platform,
                        "query_id": q["id"],
                        "topic": q["topic"],
                        "query_title": q["title"],
                        "relevant_ids": sorted(rel),
                        "ranked_ids": ranked_ids,
                        "recall_at_5": round(recall_at_k(ranked_ids, rel, k=5), 4),
                        "mrr_at_5": round(reciprocal_rank(ranked_ids, rel), 4),
                        "context_precision_at_5": round(context_precision_at_k(ranked_ids, rel, k=5), 4),
                        "context_recall_at_top_k": round(context_recall(ranked_ids, rel, k=real_top_k), 4),
                        "baseline": {k: round(v, 4) for k, v in baseline.items()},
                    }
                    all_results.append(row)

        # 3. Aggregate per brand × platform
        summary: dict[str, dict[str, float]] = {}
        for bid in EVAL_BRAND_IDS:
            for platform in PLATFORMS:
                rows = [r for r in all_results if r["brand_id"] == bid and r["platform"] == platform]
                n = len(rows)
                key = f"{bid} | {platform}"
                summary[key] = {
                    "n": n,
                    "recall_at_5": round(sum(r["recall_at_5"] for r in rows) / n, 4),
                    "mrr_at_5": round(sum(r["mrr_at_5"] for r in rows) / n, 4),
                    "context_precision_at_5": round(sum(r["context_precision_at_5"] for r in rows) / n, 4),
                    "context_recall_at_top_k": round(sum(r["context_recall_at_top_k"] for r in rows) / n, 4),
                    "baseline_recall_at_5": round(sum(r["baseline"]["recall_at_5"] for r in rows) / n, 4),
                    "baseline_mrr_at_5": round(sum(r["baseline"]["mrr_at_5"] for r in rows) / n, 4),
                    "baseline_context_precision_at_5": round(sum(r["baseline"]["context_precision_at_5"] for r in rows) / n, 4),
                    "baseline_context_recall_at_top_k": round(sum(r["baseline"]["context_recall_at_top_k"] for r in rows) / n, 4),
                }

        worst_3 = sorted(
            all_results,
            key=lambda r: (r["recall_at_5"], r["mrr_at_5"], r["context_precision_at_5"]),
        )[:3]

        payload = {
            "real_top_k_posts": real_top_k,
            "total_query_platform_evals": len(all_results),
            "cross_brand_hits": cross_brand_hits,
            "summary": summary,
            "worst_3": worst_3,
            "per_query": all_results,
        }
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        out_path = RESULTS_DIR / "retrieval_eval.json"
        out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"\nSaved {out_path}")
        print(f"Cross-brand hits: {cross_brand_hits}")
        print(f"Real RAG_TOP_K_POSTS: {real_top_k}")
        for key, vals in summary.items():
            print(f"  {key} (n={vals['n']}): R@5={vals['recall_at_5']:.3f} (rand {vals['baseline_recall_at_5']:.3f}) | MRR={vals['mrr_at_5']:.3f} (rand {vals['baseline_mrr_at_5']:.3f}) | CP@5={vals['context_precision_at_5']:.3f} (rand {vals['baseline_context_precision_at_5']:.3f}) | CR@{real_top_k}={vals['context_recall_at_top_k']:.3f} (rand {vals['baseline_context_recall_at_top_k']:.3f})")
        print("\nWorst 3 queries:")
        for w in worst_3:
            print(f"  {w['brand_id']} | {w['platform']} | {w['query_id']} [{w['topic']}]: R@5={w['recall_at_5']} MRR={w['mrr_at_5']} ranked={w['ranked_ids']} rel={w['relevant_ids']}")
    finally:
        for bid in EVAL_BRAND_IDS:
            delete_brand_data(bid, client=client, collection_name=collection_name)
        print("Cleaned up eval-ret-* brands from Qdrant.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Stop 2 retrieval evaluation.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--show-labels", action="store_true", help="Print dataset and labels without API calls.")
    group.add_argument("--run", action="store_true", help="Ingest eval brands, run retrieval eval, and clean up.")
    args = parser.parse_args()
    if args.show_labels:
        show_labels()
    else:
        run_eval()


if __name__ == "__main__":
    main()
