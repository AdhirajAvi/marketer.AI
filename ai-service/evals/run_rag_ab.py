"""Stop 8: BrandForge AI Brand Voice RAG A/B evaluation script.

Runs Experiment A (no brand context) vs Experiment B (real Qdrant RAG retrieval)
using synthetic brands ("eval-brand-a", "eval-brand-b") and 2 original ~500-word blogs.
Never touches real brands. Cleans up only eval-* brands when finished.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeoutError
from pathlib import Path
from typing import Any

AI_SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(AI_SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(AI_SERVICE_ROOT))

from app.core.config import get_gemini_model, get_qdrant_collection
from app.prompts.generator_prompts import build_generation_prompt
from app.rag.approved_posts import index_approved_post
from app.rag.ingestion import (
    DOC_TYPE_APPROVED_POST,
    DOC_TYPE_GUIDELINE,
    DOC_TYPE_PREVIOUS_POST,
    delete_brand_data,
    ingest_brand_data,
)
from app.rag.retrieval import retrieve_brand_context
from app.rag.vector_store import build_brand_filter, get_qdrant_client, is_qdrant_reachable
from app.schemas.blog import BlogInput
from app.schemas.brand import BrandProfile
from app.schemas.post import REQUIRED_PLATFORM_COUNTS, GeneratedPostsResponse, Platform
from app.schemas.rag import BrandContext, PreviousPostInput
from app.services.generation_service import find_avoid_word_violations, generate_social_posts

RESULTS_DIR = Path(__file__).resolve().parent / "results" / "rag-ab"
THIN_RESULTS_DIR = Path(__file__).resolve().parent / "results" / "rag-ab-thin"
PLATFORMS: list[Platform] = list(REQUIRED_PLATFORM_COUNTS.keys())


def _make_thin_profile(profile: BrandProfile) -> BrandProfile:
    """Return a copy of the profile with written voice fields stripped."""
    return profile.model_copy(
        update={
            "tone": [],
            "writing_style": "Not specified",
            "guidelines": "",
        }
    )

EVAL_BRANDS: list[dict[str, Any]] = [
    {
        "brand_id": "eval-brand-a",
        "profile": BrandProfile(
            brandName="ClearChart Clinical",
            description="Clinical documentation software for outpatient clinics and regional hospitals.",
            industry="Healthcare Technology",
            targetAudience="Medical directors, clinic administrators, and nurse managers",
            tone=["Calm", "Clinical", "Evidence-first"],
            writingStyle="Short declarative sentences. Zero emojis. Formal and measured.",
            preferredCTA=["Read the brief", "Request a walkthrough"],
            avoidWords=["miracle", "game-changer", "revolutionary"],
            guidelines=(
                "Write in a calm, measured, clinical register. State facts plainly without hype. "
                "Never use emojis or exclamation marks. Prefer 'supports', 'reduces', and 'documents' "
                "over superlatives. Close with a quiet, direct call to action."
            ),
        ),
        "previous_posts": [
            PreviousPostInput(platform="LinkedIn", content="Documentation delays rarely start with clinicians. They start with fragmented intake templates that force staff to enter the same observation three times before a shift ends."),
            PreviousPostInput(platform="LinkedIn", content="When a clinic standardizes discharge notes, follow-up calls become easier to track. Teams spend less time clarifying shorthand and more time confirming care steps."),
            PreviousPostInput(platform="LinkedIn", content="Audit readiness is built into daily habits, not quarterly sprints. Clear timestamps and structured fields keep records reviewable without extra spreadsheets."),
            PreviousPostInput(platform="LinkedIn", content="Small clinics often hesitate to revise charting workflows during busy seasons. A staged rollout across one department limits disruption and surfaces edge cases early."),
            PreviousPostInput(platform="X", content="Clear notes shorten handoffs. Start by removing duplicate fields from intake forms. #HealthOps"),
            PreviousPostInput(platform="X", content="Structured documentation supports patient safety by keeping medication histories easy to scan. #ClinicalOps"),
            PreviousPostInput(platform="X", content="Before adding new software, map where staff copy data twice. That is usually the bottleneck. #HealthcareIT"),
            PreviousPostInput(platform="X", content="Quiet reliability matters more than novelty in clinical workflows. Read the brief. #HealthTech"),
            PreviousPostInput(platform="Instagram", content="Every outpatient visit generates a chain of handoffs. Clean templates help nurses and physicians share the same context without chasing missing lines. Read the brief. #ClinicalWorkflow #HealthcareOperations"),
            PreviousPostInput(platform="Instagram", content="Predictable charting routines protect end-of-day focus. Keep fields purposeful and review notes on a consistent schedule. #MedicalAdmin #ClinicOps"),
            PreviousPostInput(platform="Facebook", content="Clinic managers tell us the hardest part of onboarding new staff is inconsistent note formats. A concise template library helps new clinicians align on day one. Read the brief to review the checklist."),
            PreviousPostInput(platform="Facebook", content="Reliable records make referrals calmer for both patients and front-desk teams. Consistent summaries reduce back-and-forth phone calls. Request a walkthrough when your team is ready."),
        ],
        "approved_posts": [
            ("eval-camp-a1", "eval-post-a1", "LinkedIn", "Consistent charting standards reduce cognitive load during shift changes. When every nurse knows where to find pending tasks, fewer items linger overnight. Request a walkthrough to see our structured note layout."),
            ("eval-camp-a1", "eval-post-a2", "X", "Good documentation is quiet work. Clear fields keep care teams aligned without extra meetings. Read the brief. #ClinicalOps"),
        ],
    },
    {
        "brand_id": "eval-brand-b",
        "profile": BrandProfile(
            brandName="SnapShip Dev",
            description="Lightweight preview-deploy CLI for indie builders and fast-moving product teams.",
            industry="Developer Tools",
            targetAudience="Full-stack developers, indie hackers, and startup engineers",
            tone=["Warm", "Punchy", "Playful"],
            writingStyle="Short snappy lines, casual contractions, rhetorical questions, light emojis.",
            preferredCTA=["Try the CLI", "Drop your workflow below"],
            avoidWords=["synergy", "leverage", "paradigm"],
            guidelines=(
                "Sound like a friendly senior dev chatting in Slack. Keep hooks punchy and playful. "
                "Use casual contractions (don't, won't, you're). Ask questions that invite devs to reply. "
                "1 to 2 emojis are welcome where natural on LinkedIn and X, more on Instagram."
            ),
        ),
        "previous_posts": [
            PreviousPostInput(platform="LinkedIn", content="Still waiting 12 minutes for a staging branch to build just to check one button color? 😅\n\nSame — until we started spinning up preview links straight from the terminal.\n\nNo ticket. No Slack ping. Just a link your designer can click right now.\n\nTry the CLI this week and tell me what broke first."),
            PreviousPostInput(platform="LinkedIn", content="Hot take: most broken demos aren't code bugs. They're 'wrong branch deployed' bugs. 🚀\n\nFast preview URLs turn Friday reviews from panic into a 3-minute sanity check.\n\nDrop your workflow below — how does your team preview PRs today?"),
            PreviousPostInput(platform="LinkedIn", content="Your side project deserves shipping energy, not YAML therapy. 🛠️\n\nWe trimmed our preview config down to one command so you can stay in flow instead of babysitting pipelines.\n\nTry the CLI and ship something small today."),
            PreviousPostInput(platform="LinkedIn", content="Ever pushed a tweak, waited for CI, grabbed coffee, and STILL forgot what you changed? ☕\n\nShort feedback loops keep devs happy and PRs tiny.\n\nDrop your workflow below if you're fighting slow deploys."),
            PreviousPostInput(platform="X", content="Life's too short to debug staging YAML at 11pm. Ship a preview URL in seconds and go to bed 😅 Try the CLI! #DevTools #IndieDev"),
            PreviousPostInput(platform="X", content="Tiny PRs + instant preview links = way fewer 'works on my machine' moments 🚀 Drop your workflow below! #WebDev"),
            PreviousPostInput(platform="X", content="Quick question: what's the slowest step in your deploy loop right now? 👇 #Coding"),
            PreviousPostInput(platform="X", content="Stop sharing localhost screenshots in Slack. Send a live preview link instead 😎 Try the CLI #ShipFast"),
            PreviousPostInput(platform="Instagram", content="POV: you sent a live preview link before your teammate finished typing 'is it up yet?' 😂\n\nLess waiting, more building, happier Fridays! 🛠️✨\n\nTry the CLI and tag a dev friend who hates slow CI. #DevLife #IndieHacker #WebDev #ShipFast #CodingHumor"),
            PreviousPostInput(platform="Instagram", content="YAML config shouldn't take longer than the feature itself! 😅\n\nKeep your deploy loop tiny so you can focus on the fun parts of building.\n\nDrop your workflow below! 👇🔥 #FullStack #DevTools #StartupDev #BuildInPublic #TechLife"),
            PreviousPostInput(platform="Facebook", content="We asked 20 builders what drains their momentum most on a weekend project. Almost everyone said the same thing: fighting deploy config instead of building features! 😅\n\nWhat's your biggest weekend-project blocker? Drop your workflow below!"),
            PreviousPostInput(platform="Facebook", content="Nothing beats that moment when a designer clicks your preview link, approves the tweak, and you merge before lunch. 🚀\n\nTry the CLI on your next PR and let us know how fast it felt!"),
        ],
        "approved_posts": [
            ("eval-camp-b1", "eval-post-b1", "LinkedIn", "Slow staging environments quietly kill curiosity. When a tweak takes 15 minutes to test, you stop experimenting. ⚡\n\nGive yourself fast preview links and watch how much bolder your product fixes get.\n\nDrop your workflow below!"),
            ("eval-camp-b1", "eval-post-b2", "X", "Good DX feels like magic — zero Slack pings, just a live link and a quick 'lgtm' 🚀 Try the CLI #DevTools"),
        ],
    },
]

EVAL_BLOGS: list[BlogInput] = [
    BlogInput(
        title="Simplifying Hand-offs Without Adding Another Meeting",
        content=(
            "Cross-functional teams rarely lose time during deep work. They lose time in the gaps between steps, "
            "when one person finishes a task and the next person tries to reconstruct what happened. "
            "Most organizations respond to messy hand-offs by scheduling another status call. "
            "That usually trades one interruption for several smaller interruptions across the calendar.\n\n"
            "A calmer alternative is to standardize the artifact that travels between roles. "
            "Whether that artifact is a clinic intake sheet, a design review request, or a pull request description, "
            "its structure matters more than its length. When the same core questions appear in the same order every time, "
            "reviewers stop hunting for missing details.\n\n"
            "Start with a plain checklist that answers three things: what changed, what decision is needed, "
            "and what happens if no one responds before tomorrow. Remove optional fields that people routinely skip. "
            "Every unused box adds visual noise and makes the required fields harder to notice.\n\n"
            "Visibility also improves when status lives next to the work instead of in a separate tracker. "
            "Teams that copy updates between documents, chat threads, and spreadsheets inevitably fall out of sync. "
            "Picking one canonical home for updates cuts duplicate typing and keeps newcomers oriented.\n\n"
            "When rolling out a cleaner hand-off template, avoid trying to redesign every department at once. "
            "Pilot the format inside a single team for a short cycle, gather feedback from the people who fill it out daily, "
            "and adjust the labels until they match how the team actually talks. "
            "If a template requires a training manual to understand, it is still too complicated.\n\n"
            "Clear written hand-offs do not eliminate conversation. They save live conversation for the moments "
            "that genuinely require judgment, empathy, or trade-offs. Over time, teams spend fewer afternoons "
            "repeating facts that could have been scanned in a minute and more time finishing meaningful work."
        ),
    ),
    BlogInput(
        title="Why Small Workflow Fixes Beat Massive Rewrites",
        content=(
            "When a process feels slow, leaders are often tempted to tear everything down and launch a sweeping rewrite. "
            "In practice, targeted adjustments inside existing routines usually deliver faster relief with lower risk. "
            "In a 2025 operational survey of 180 mid-sized teams, 68 percent reported that incremental template and tooling "
            "tweaks shipped within 14 days, compared to 21 percent for full platform replacements.\n\n"
            "The difference comes down to adoption friction. A sweeping overhaul forces everyone to relearn daily habits "
            "at the same time, often causing temporary drops in output and quiet workarounds in spreadsheets or chat. "
            "By contrast, removing two redundant approval steps or trimming a bloated review form respects muscle memory "
            "while eliminating real drag.\n\n"
            "Consider turnaround time. Teams that measured baseline wait times before making changes saw hand-off delays "
            "shrink from an average of 46 hours to 19 hours after focusing on their single slowest bottleneck. "
            "They did not need a new department or a six-month migration plan. They simply removed duplicate entry "
            "and made ownership visible at each stage.\n\n"
            "Budget discipline matters too. Full rewrites frequently exceed initial estimates because hidden edge cases "
            "only surface once legacy steps are turned off. In the same survey, teams running small quarterly experiments "
            "kept tooling rework costs under 12 percent of their annual operations budget, while keeping team satisfaction "
            "stable during busy periods.\n\n"
            "A practical cadence starts with one metric and one bottleneck per month. Ask the team where they wait longest "
            "or copy the same text twice. Test a narrow fix for 30 days, compare before-and-after wait times, "
            "and keep only the changes that hold up under real workload. "
            "Small, repeatable improvements compound quietly until the workflow feels effortless—without risking a stalled launch."
        ),
    ),
]


EVAL_BRAND_IDS: tuple[str, ...] = (
    "eval-brand-a",
    "eval-brand-b",
    "eval-brand-single",
    "eval-brand-never-ingested",
)
CALL_PACING_SECONDS = 6
RETRY_DELAYS_SECONDS: tuple[int, ...] = (15, 45)
GENERATION_TIMEOUT_SECONDS = 120
MAX_CONSECUTIVE_FAILURES = 3


def _extract_error_info(exc: BaseException, *, max_message_len: int | None = 200) -> dict[str, Any]:
    """Extract safe error metadata (class, HTTP status code, message)."""
    status_code: int | None = None
    for attr in ("code", "status", "status_code"):
        value = getattr(exc, attr, None)
        if isinstance(value, int):
            status_code = value
            break
    if status_code is None:
        response = getattr(exc, "response", None)
        value = getattr(response, "status_code", None) if response is not None else None
        if isinstance(value, int):
            status_code = value

    raw_message = " ".join(str(exc).split())
    message = raw_message[:max_message_len] if max_message_len is not None else raw_message
    return {
        "error": type(exc).__name__,
        "status_code": status_code,
        "message": message,
    }


def _is_retryable_status(status_code: int | None) -> bool:
    return status_code is not None and (status_code == 429 or 500 <= status_code < 600)


def _call_with_timeout(fn, timeout_seconds: int = GENERATION_TIMEOUT_SECONDS):
    executor = ThreadPoolExecutor(max_workers=1)
    future = executor.submit(fn)
    try:
        return future.result(timeout=timeout_seconds)
    except FuturesTimeoutError as exc:
        raise TimeoutError(f"Generation timed out after {timeout_seconds}s") from exc
    finally:
        try:
            executor.shutdown(wait=False, cancel_futures=True)
        except Exception as shutdown_exc:
            print(f"Executor shutdown warning: {type(shutdown_exc).__name__}")


def _run_generation_with_policy(brand: BrandProfile, blog: BlogInput, brand_context: BrandContext | None):
    """Run one Gemini generation with 120s timeout and bounded 5xx/429 retries."""
    max_attempts = 1 + len(RETRY_DELAYS_SECONDS)
    for attempt in range(max_attempts):
        try:
            return _call_with_timeout(
                lambda: generate_social_posts(
                    brand=brand,
                    blog=blog,
                    brand_context=brand_context,
                ),
                timeout_seconds=GENERATION_TIMEOUT_SECONDS,
            )
        except KeyboardInterrupt:
            raise
        except Exception as exc:
            info = _extract_error_info(exc)
            if attempt < len(RETRY_DELAYS_SECONDS) and _is_retryable_status(info["status_code"]):
                delay = RETRY_DELAYS_SECONDS[attempt]
                print(
                    f"  Retry {attempt + 1}/{len(RETRY_DELAYS_SECONDS)} in {delay}s "
                    f"(error={info['error']}, status={info['status_code']}, msg={info['message']})"
                )
                time.sleep(delay)
                continue
            raise


def _load_existing_run(path: Path) -> dict[str, Any] | None:
    """Return cached run dict if it already has posts; None if missing or error-only."""
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if isinstance(data, dict) and isinstance(data.get("posts"), list) and "error" not in data:
        return data
    return None


def _run_label(bid: str, blog_idx: int, condition: str, run_num: int) -> str:
    return f"{bid}_blog{blog_idx + 1}_{condition}_run{run_num}"


def _count_eval_points(client, collection_name: str, brand_id: str) -> int:
    if not client.collection_exists(collection_name):
        return 0
    return client.count(
        collection_name=collection_name,
        count_filter=build_brand_filter(brand_id),
        exact=True,
    ).count


def _extract_numbers(text: str) -> set[str]:
    normalized = re.sub(r"(?<=\d),(?=\d)", "", text)
    return set(re.findall(r"\b\d+(?:\.\d+)?\b", normalized))


def _tokenize_words(text: str) -> list[str]:
    normalized = text.lower().replace("\u2019", "'")
    return re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)*", normalized)


def _has_copied_ngram(post_text: str, reference_texts: list[str], n: int = 8) -> bool:
    post_words = _tokenize_words(post_text)
    if len(post_words) < n:
        return False
    post_ngrams = {tuple(post_words[i : i + n]) for i in range(len(post_words) - n + 1)}
    for reference in reference_texts:
        ref_words = _tokenize_words(reference)
        if len(ref_words) < n:
            continue
        for i in range(len(ref_words) - n + 1):
            if tuple(ref_words[i : i + n]) in post_ngrams:
                return True
    return False


def _compute_run_stats(
    result: GeneratedPostsResponse,
    blog: BlogInput,
    avoid_words: list[str],
    all_retrieved_texts: list[str],
) -> dict[str, Any]:
    counts = Counter(post.platform for post in result.posts)
    dist_ok = all(counts.get(p, 0) == req for p, req in REQUIRED_PLATFORM_COUNTS.items())

    x_post_lengths: list[int] = []
    x_over_280 = 0
    for post in result.posts:
        if post.platform == "X":
            hashtags_text = " ".join(f"#{t.lstrip('#')}" for t in post.hashtags if t.strip())
            parts = [part for part in (post.content, hashtags_text, post.cta) if part]
            full_len = len(" ".join(parts))
            x_post_lengths.append(full_len)
            if full_len > 280:
                x_over_280 += 1

    avoid_hits = len(find_avoid_word_violations(result, avoid_words))

    blog_numbers = _extract_numbers(f"{blog.title} {blog.content}")
    numbers_to_review: list[str] = []
    copied_posts = 0
    lengths_by_platform: dict[str, list[int]] = {p: [] for p in PLATFORMS}

    for post in result.posts:
        lengths_by_platform[post.platform].append(len(post.content))
        hashtags_text = " ".join(f"#{t.lstrip('#')}" for t in post.hashtags if t.strip())
        post_numbers = _extract_numbers(f"{post.content} {post.cta} {hashtags_text}")
        extra = sorted(post_numbers - blog_numbers)
        numbers_to_review.extend(extra)
        if all_retrieved_texts and _has_copied_ngram(
            f"{post.content} {post.cta}", all_retrieved_texts, n=8
        ):
            copied_posts += 1

    avg_lengths = {
        p: round(sum(vals) / len(vals), 1) if vals else 0.0
        for p, vals in lengths_by_platform.items()
    }

    return {
        "distribution_ok": dist_ok,
        "platform_counts": dict(counts),
        "x_post_lengths": x_post_lengths,
        "x_over_280": x_over_280,
        "avoid_word_hits": avoid_hits,
        "numbers_to_review_count": len(numbers_to_review),
        "numbers_to_review": numbers_to_review,
        "copied_8plus_words_posts": copied_posts,
        "avg_length_by_platform": avg_lengths,
    }


def _flatten_examples(ctx: BrandContext) -> list[str]:
    items: list[str] = []
    for posts in ctx.example_posts.values():
        items.extend(posts)
    return items


def _avg_stats(records: list[dict[str, Any]], total_attempted: int) -> dict[str, Any]:
    n = len(records)
    if n == 0:
        return {
            "runs_succeeded": 0,
            "runs_attempted": total_attempted,
            "distribution_ok_count": 0,
            "x_over_280_avg": 0.0,
            "avoid_word_hits_avg": 0.0,
            "numbers_to_review_avg": 0.0,
            "copied_8plus_words_avg": 0.0,
            "avg_length_by_platform": {p: 0.0 for p in PLATFORMS},
        }
    return {
        "runs_succeeded": n,
        "runs_attempted": total_attempted,
        "distribution_ok_count": sum(1 for r in records if r["distribution_ok"]),
        "x_over_280_avg": round(sum(r["x_over_280"] for r in records) / n, 2),
        "avoid_word_hits_avg": round(sum(r["avoid_word_hits"] for r in records) / n, 2),
        "numbers_to_review_avg": round(sum(r["numbers_to_review_count"] for r in records) / n, 2),
        "copied_8plus_words_avg": round(sum(r["copied_8plus_words_posts"] for r in records) / n, 2),
        "avg_length_by_platform": {
            p: round(sum(r["avg_length_by_platform"][p] for r in records) / n, 1)
            for p in PLATFORMS
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Stop 8: BrandForge AI Brand Voice RAG A/B eval")
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Confirm and execute live Gemini and embedding API calls.",
    )
    parser.add_argument(
        "--fresh",
        action="store_true",
        help="Ignore existing completed run files and regenerate all runs.",
    )
    parser.add_argument(
        "--smoke",
        action="store_true",
        help="Make exactly 1 no-context call (eval-brand-a, blog 1, condition A) with no Qdrant calls.",
    )
    parser.add_argument(
        "--thin-profile",
        action="store_true",
        help="Strip tone, writing_style, and guidelines from the generator prompt for both A and B; write to evals/results/rag-ab-thin/.",
    )
    args = parser.parse_args()

    collection = get_qdrant_collection()
    results_dir = THIN_RESULTS_DIR if args.thin_profile else RESULTS_DIR

    if args.smoke:
        print("=== STOP 8 SMOKE CALL COUNTS ===")
        print("Gemini generate_content calls: 1 (eval-brand-a, blog 1, A_no_context, no Qdrant/seeding)")
        print("Embedding calls: 0")
        print("Model:", get_gemini_model())
        if not args.yes:
            print("Dry run only: pass --yes to execute the smoke call.")
            return
        try:
            smoke_brand = (
                _make_thin_profile(EVAL_BRANDS[0]["profile"])
                if args.thin_profile
                else EVAL_BRANDS[0]["profile"]
            )
            result = _run_generation_with_policy(
                brand=smoke_brand,
                blog=EVAL_BLOGS[0],
                brand_context=None,
            )
            counts = dict(Counter(p.platform for p in result.posts))
            print(json.dumps({"outcome": "ok", "post_count": len(result.posts), "platform_counts": counts}, indent=2))
        except Exception as exc:
            info = _extract_error_info(exc, max_message_len=None)
            print(json.dumps({"outcome": "error", **info}, indent=2))
            raise SystemExit(1)
        return

    # Plan which runs are skipped via resume vs executed
    total_runs = 0
    skipped_labels: set[str] = set()
    retrieval_pairs_needed: set[tuple[int, int]] = set()
    for b_idx, item in enumerate(EVAL_BRANDS):
        bid = item["brand_id"]
        for blog_idx in range(len(EVAL_BLOGS)):
            for condition in ("A_no_context", "B_rag"):
                for run_num in (1, 2):
                    total_runs += 1
                    label = _run_label(bid, blog_idx, condition, run_num)
                    if not args.fresh and _load_existing_run(results_dir / f"{label}.json") is not None:
                        skipped_labels.add(label)
                    else:
                        retrieval_pairs_needed.add((b_idx, blog_idx))
    gemini_calls_needed = total_runs - len(skipped_labels)
    retrieval_embedding_calls = 5 * len(retrieval_pairs_needed)
    seed_embedding_calls = (2 + 4) if gemini_calls_needed > 0 or True else 0
    failure_embedding_calls = 10
    total_embedding_calls = seed_embedding_calls + retrieval_embedding_calls + failure_embedding_calls

    print("=== STOP 8 CALL COUNTS ===")
    print(
        f"Gemini generate_content calls: {gemini_calls_needed} "
        f"({total_runs} total - {len(skipped_labels)} resumed/skipped)"
    )
    print(
        f"Embedding calls: {seed_embedding_calls + retrieval_embedding_calls} for A/B "
        f"(2 ingest + 4 approved_post + {retrieval_embedding_calls} retrieval queries across "
        f"{len(retrieval_pairs_needed)} brand/blog pairs) + {failure_embedding_calls} for failure tests "
        f"= {total_embedding_calls} total (+1 if collection must be created)"
    )
    print("Model:", get_gemini_model())
    print("Collection:", collection)
    print("Thin profile:", args.thin_profile)
    print("Results dir:", results_dir)

    if not args.yes:
        print("Dry run only: pass --yes to execute live API calls.")
        return

    if not is_qdrant_reachable(timeout=3):
        raise SystemExit("Qdrant is not reachable on http://localhost:6333. Start it first.")

    results_dir.mkdir(parents=True, exist_ok=True)
    client = get_qdrant_client(timeout=15)

    # Assert Experiment A prompt equals empty-context prompt byte-for-byte
    sample_b = (
        _make_thin_profile(EVAL_BRANDS[0]["profile"])
        if args.thin_profile
        else EVAL_BRANDS[0]["profile"]
    )
    sample_blog = EVAL_BLOGS[0]
    assert build_generation_prompt(sample_b, sample_blog, brand_context=None) == build_generation_prompt(
        sample_b, sample_blog, brand_context=BrandContext()
    ), "Experiment A prompt must match empty-context prompt!"

    all_records: list[dict[str, Any]] = []
    failed_runs: list[dict[str, Any]] = []
    sample_retrieval_meta: dict[str, Any] = {}
    side_by_side: dict[str, dict[str, Any]] = {}
    failure_results: dict[str, Any] = {}
    initial_counts: dict[str, int] = {}
    circuit_breaker_tripped = False
    consecutive_failures = 0
    calls_made = 0

    try:
        # Check and clean any leftover eval-* vectors before seeding
        initial_counts = {
            bid: _count_eval_points(client, collection, bid) for bid in EVAL_BRAND_IDS
        }
        print("Initial eval point counts:", json.dumps(initial_counts))
        for cleanup_id in EVAL_BRAND_IDS:
            delete_brand_data(cleanup_id, client=client, collection_name=collection)

        # Seed ONLY eval-brand-a and eval-brand-b
        for item in EVAL_BRANDS:
            bid = item["brand_id"]
            g_count, p_count = ingest_brand_data(
                brand_id=bid,
                guidelines=item["profile"].guidelines,
                previous_posts=item["previous_posts"],
                client=client,
                collection_name=collection,
            )
            for camp_id, post_id, platform, content in item["approved_posts"]:
                index_approved_post(
                    brand_id=bid,
                    campaign_id=camp_id,
                    post_id=post_id,
                    platform=platform,
                    content=content,
                    client=client,
                    collection_name=collection,
                )
            print(
                f"Seeded {bid}: {g_count} guideline chunks, {p_count} previous posts, "
                f"{len(item['approved_posts'])} approved posts"
            )

        for b_idx, item in enumerate(EVAL_BRANDS):
            if circuit_breaker_tripped:
                break
            bid = item["brand_id"]
            profile = item["profile"]
            gen_profile = _make_thin_profile(profile) if args.thin_profile else profile

            for blog_idx, blog in enumerate(EVAL_BLOGS):
                if circuit_breaker_tripped:
                    break

                ctx: BrandContext | None = None
                all_retrieved_texts: list[str] = []
                if (b_idx, blog_idx) in retrieval_pairs_needed or (b_idx == 0 and blog_idx == 1):
                    # Real retrieval once per (brand, blog) — used in prompt for B only,
                    # and as copy-check reference for BOTH A and B.
                    ctx = retrieve_brand_context(
                        brand_id=bid,
                        blog_title=blog.title,
                        blog_text=blog.content,
                        platforms=PLATFORMS,
                        client=client,
                        collection_name=collection,
                    )
                    all_retrieved_texts = list(ctx.guideline_chunks) + _flatten_examples(ctx)

                if b_idx == 0 and blog_idx == 1 and ctx is not None:
                    # Capture retrieved chunk counts & documentTypes (no full text) for 1 sample
                    g_pts = client.count(
                        collection_name=collection,
                        count_filter=build_brand_filter(bid, document_types=[DOC_TYPE_GUIDELINE]),
                        exact=True,
                    ).count
                    p_pts = client.count(
                        collection_name=collection,
                        count_filter=build_brand_filter(bid, document_types=[DOC_TYPE_PREVIOUS_POST]),
                        exact=True,
                    ).count
                    a_pts = client.count(
                        collection_name=collection,
                        count_filter=build_brand_filter(bid, document_types=[DOC_TYPE_APPROVED_POST]),
                        exact=True,
                    ).count
                    sample_retrieval_meta = {
                        "brand_id": bid,
                        "blog_title": blog.title,
                        "retrieved_guideline_chunks": len(ctx.guideline_chunks),
                        "retrieved_example_counts_by_platform": {
                            p: len(ctx.example_posts.get(p, [])) for p in PLATFORMS
                        },
                        "stored_counts_by_doc_type": {
                            DOC_TYPE_GUIDELINE: g_pts,
                            DOC_TYPE_PREVIOUS_POST: p_pts,
                            DOC_TYPE_APPROVED_POST: a_pts,
                        },
                    }

                for condition in ("A_no_context", "B_rag"):
                    if circuit_breaker_tripped:
                        break
                    for run_num in (1, 2):
                        label = _run_label(bid, blog_idx, condition, run_num)
                        run_path = results_dir / f"{label}.json"

                        if not args.fresh:
                            cached = _load_existing_run(run_path)
                            if cached is not None:
                                print(f"Skipping {label} (loaded existing completed run).")
                                all_records.append(cached)
                                if blog_idx == 1 and run_num == 1:
                                    first_li = next(p["content"] for p in cached["posts"] if p["platform"] == "LinkedIn")
                                    first_x = next(p["content"] for p in cached["posts"] if p["platform"] == "X")
                                    side_by_side.setdefault(bid, {})[condition] = {
                                        "LinkedIn": first_li,
                                        "X": first_x,
                                    }
                                continue

                        if calls_made > 0:
                            print(f"Pacing: waiting {CALL_PACING_SECONDS}s before next Gemini call...")
                            time.sleep(CALL_PACING_SECONDS)

                        print(f"Running {label}...")
                        use_ctx = None if condition == "A_no_context" else ctx
                        calls_made += 1
                        try:
                            result = _run_generation_with_policy(
                                brand=gen_profile,
                                blog=blog,
                                brand_context=use_ctx,
                            )
                        except KeyboardInterrupt:
                            raise
                        except Exception as exc:
                            err_info = _extract_error_info(exc)
                            err_record = {
                                "label": label,
                                "brand_id": bid,
                                "blog_index": blog_idx + 1,
                                "blog_title": blog.title,
                                "condition": condition,
                                "run": run_num,
                                **err_info,
                            }
                            failed_runs.append(err_record)
                            run_path.write_text(
                                json.dumps(err_record, indent=2, ensure_ascii=False),
                                encoding="utf-8",
                            )
                            print(
                                f"  ERROR in {label}: error={err_info['error']} "
                                f"status={err_info['status_code']} msg={err_info['message']}"
                            )
                            consecutive_failures += 1
                            if consecutive_failures >= MAX_CONSECUTIVE_FAILURES:
                                print(
                                    f"Circuit breaker tripped after {consecutive_failures} consecutive failed runs. "
                                    "Stopping generation calls."
                                )
                                circuit_breaker_tripped = True
                                break
                            continue

                        consecutive_failures = 0
                        stats = _compute_run_stats(
                            result=result,
                            blog=blog,
                            avoid_words=profile.avoid_words,
                            all_retrieved_texts=all_retrieved_texts,
                        )
                        record = {
                            "label": label,
                            "brand_id": bid,
                            "blog_index": blog_idx + 1,
                            "blog_title": blog.title,
                            "condition": condition,
                            "run": run_num,
                            "stats": stats,
                            "posts": [p.model_dump() for p in result.posts],
                        }
                        all_records.append(record)
                        run_path.write_text(
                            json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8"
                        )

                        if blog_idx == 1 and run_num == 1:
                            first_li = next(p.content for p in result.posts if p.platform == "LinkedIn")
                            first_x = next(p.content for p in result.posts if p.platform == "X")
                            side_by_side.setdefault(bid, {})[condition] = {
                                "LinkedIn": first_li,
                                "X": first_x,
                            }

        if not circuit_breaker_tripped:
            # Failure tests (live Qdrant, 0 Gemini calls)
            # 1. Cross-brand isolation on real Qdrant
            ctx_a = retrieve_brand_context(
                "eval-brand-a", EVAL_BLOGS[0].title, EVAL_BLOGS[0].content, ["LinkedIn", "X"],
                client=client, collection_name=collection,
            )
            b_leak = any(
                marker in " ".join(ctx_a.guideline_chunks + _flatten_examples(ctx_a)).lower()
                for marker in ("yaml", "snapship", "slack", "indie")
            )
            failure_results["cross_brand_leak_detected"] = b_leak

            # 2. Brand never ingested -> empty context
            ctx_never = retrieve_brand_context(
                "eval-brand-never-ingested", EVAL_BLOGS[0].title, EVAL_BLOGS[0].content, ["LinkedIn", "X"],
                client=client, collection_name=collection,
            )
            failure_results["never_ingested_empty"] = not ctx_never.has_context()

            # 3. Single-platform brand
            ingest_brand_data(
                "eval-brand-single",
                guidelines="",
                previous_posts=[PreviousPostInput(platform="X", content="Only X data exists here.")],
                client=client,
                collection_name=collection,
            )
            ctx_single = retrieve_brand_context(
                "eval-brand-single", EVAL_BLOGS[0].title, EVAL_BLOGS[0].content, ["LinkedIn", "X"],
                client=client, collection_name=collection,
            )
            failure_results["single_platform_has_x_only"] = (
                "X" in ctx_single.example_posts and "LinkedIn" not in ctx_single.example_posts
            )
            delete_brand_data("eval-brand-single", client=client, collection_name=collection)

            # 4. Scoped deletes on eval-brand-a (postId -> campaignId -> brand)
            before_a = _count_eval_points(client, collection, "eval-brand-a")
            before_b = _count_eval_points(client, collection, "eval-brand-b")
            delete_brand_data("eval-brand-a", post_id="eval-post-a1", client=client, collection_name=collection)
            after_post_a = _count_eval_points(client, collection, "eval-brand-a")
            delete_brand_data("eval-brand-a", campaign_id="eval-camp-a1", client=client, collection_name=collection)
            after_camp_a = _count_eval_points(client, collection, "eval-brand-a")
            after_camp_b = _count_eval_points(client, collection, "eval-brand-b")

            failure_results["scoped_delete_counts"] = {
                "brand_a_before": before_a,
                "brand_a_after_post_delete": after_post_a,
                "brand_a_after_campaign_delete": after_camp_a,
                "brand_b_before": before_b,
                "brand_b_after_deletes": after_camp_b,
            }
            failure_results["scoped_delete_assertions"] = {
                "post_delete_dropped_by_1": (after_post_a == before_a - 1),
                "campaign_delete_dropped_by_1_more": (after_camp_a == after_post_a - 1),
                "brand_b_unchanged": (after_camp_b == before_b),
            }
    finally:
        # Always clean up ONLY the four eval-* brands, including on KeyboardInterrupt
        for cleanup_id in EVAL_BRAND_IDS:
            try:
                delete_brand_data(cleanup_id, client=client, collection_name=collection)
            except Exception as exc:
                print(f"Cleanup warning for {cleanup_id}: {type(exc).__name__}")

    final_counts = {
        bid: _count_eval_points(client, collection, bid) for bid in EVAL_BRAND_IDS
    }

    a_records = [r["stats"] for r in all_records if r["condition"] == "A_no_context"]
    b_records = [r["stats"] for r in all_records if r["condition"] == "B_rag"]
    a_attempted = len(a_records) + sum(1 for r in failed_runs if r["condition"] == "A_no_context")
    b_attempted = len(b_records) + sum(1 for r in failed_runs if r["condition"] == "B_rag")
    avg_a = _avg_stats(a_records, a_attempted)
    avg_b = _avg_stats(b_records, b_attempted)

    summary_payload = {
        "sample_size": "2 synthetic brands (12 previous + 2 approved posts each), 2 blogs, 2 runs per condition (16 generations attempted)",
        "thin_profile": args.thin_profile,
        "results_dir": str(results_dir),
        "circuit_breaker_tripped": circuit_breaker_tripped,
        "initial_eval_point_counts": initial_counts,
        "averages": {"A_no_context": avg_a, "B_rag": avg_b},
        "failed_runs": failed_runs,
        "sample_retrieval_meta": sample_retrieval_meta,
        "failure_results": failure_results,
        "final_eval_point_counts": final_counts,
        "side_by_side_blog2_run1": side_by_side,
        "per_run_stats": [
            {
                "label": r["label"],
                "condition": r["condition"],
                **r["stats"],
            }
            for r in all_records
        ],
    }

    (results_dir / "stats.json").write_text(
        json.dumps(summary_payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    lines = [
        "# Stop 8 — Brand Voice RAG A/B Summary",
        "",
        f"Sample size: {summary_payload['sample_size']}.",
        "Note: This small synthetic run shows direction, not proof. No quality scores or improvement percentages are claimed.",
        "",
        "## Condition Averages",
        "",
        "| Metric | A (no context) | B (RAG) |",
        "| --- | --- | --- |",
        f"| Runs succeeded | {avg_a['runs_succeeded']} / {avg_a['runs_attempted']} | {avg_b['runs_succeeded']} / {avg_b['runs_attempted']} |",
        f"| 3/2/3/2 passed | {avg_a['distribution_ok_count']} / {avg_a['runs_succeeded']} | {avg_b['distribution_ok_count']} / {avg_b['runs_succeeded']} |",
        f"| X > 280 chars (avg, incl. hashtags & CTA) | {avg_a['x_over_280_avg']} | {avg_b['x_over_280_avg']} |",
        f"| Avoid-word hits (avg) | {avg_a['avoid_word_hits_avg']} | {avg_b['avoid_word_hits_avg']} |",
        f"| Numbers to review (avg)* | {avg_a['numbers_to_review_avg']} | {avg_b['numbers_to_review_avg']} |",
        f"| 8+ consecutive copied words (avg, vs retrieved guidelines + examples) | {avg_a['copied_8plus_words_avg']} | {avg_b['copied_8plus_words_avg']} |",
        f"| Avg len LinkedIn | {avg_a['avg_length_by_platform']['LinkedIn']} | {avg_b['avg_length_by_platform']['LinkedIn']} |",
        f"| Avg len Instagram | {avg_a['avg_length_by_platform']['Instagram']} | {avg_b['avg_length_by_platform']['Instagram']} |",
        f"| Avg len X | {avg_a['avg_length_by_platform']['X']} | {avg_b['avg_length_by_platform']['X']} |",
        f"| Avg len Facebook | {avg_a['avg_length_by_platform']['Facebook']} | {avg_b['avg_length_by_platform']['Facebook']} |",
        "",
        "*Note on \"Numbers to review\": spelled-out numbers rendered as digits (e.g., \"three\" -> \"3\") will appear here for manual review.",
        "",
        "## Scoped Delete Assertions",
        "",
        f"```json\n{json.dumps(failure_results.get('scoped_delete_assertions', {}), indent=2)}\n```",
        "",
        "## Final Eval Brand Point Counts After Cleanup",
        "",
        f"```json\n{json.dumps(final_counts, indent=2)}\n```",
    ]
    (results_dir / "summary.md").write_text("\n".join(lines), encoding="utf-8")
    print("=== DONE ===")
    print(
        json.dumps(
            {
                "circuit_breaker_tripped": circuit_breaker_tripped,
                "initial_eval_point_counts": initial_counts,
                "averages": summary_payload["averages"],
                "failed_runs": failed_runs,
                "sample_retrieval_meta": sample_retrieval_meta,
                "failure_results": failure_results,
                "final_eval_point_counts": final_counts,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
