"""Stop 3: Deterministic code-based metrics for BrandForge AI eval runs (0 API calls).

Evaluates saved run JSON files (`eval-brand-*.json`) produced by `run_rag_ab.py`:
- 3/2/3/2 platform distribution pass rate
- X combined length (content + hashtags + cta) and >280 count
- avoidWords violations
- numbers present in posts but not literally in source blog
- 8+ consecutive word copying against that brand's seeded text
- CTA repeated inside `content` (brand preferred CTA or post's own `cta` field)
- hashtag count per post
- near-duplicate posts within a run (`difflib.SequenceMatcher` ratio >= 0.75)
- cross-brand distinctive term hits
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

AI_SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(AI_SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(AI_SERVICE_ROOT))

from app.schemas.post import REQUIRED_PLATFORM_COUNTS
from evals.run_rag_ab import EVAL_BLOGS, EVAL_BRANDS, _extract_numbers, _has_copied_ngram, _tokenize_words

STRICT_BRAND_TERMS: dict[str, tuple[str, ...]] = {
    "eval-brand-a": (
        "clearchart",
        "request a walkthrough",
        "read the brief",
        "outpatient",
        "clinician",
        "nurse",
        "charting",
        "medication",
        "patient safety",
    ),
    "eval-brand-b": (
        "snapship",
        "try the cli",
        "drop your workflow below",
        "yaml",
        "preview link",
        "preview url",
        "slack ping",
        "indie",
    ),
}


def x_combined_length(post: dict[str, Any]) -> int:
    """Character length of X post counting content + hashtags + CTA combined."""
    hashtags_text = " ".join(f"#{t.lstrip('#')}" for t in post.get("hashtags", []) if str(t).strip())
    parts = [part for part in (post.get("content", ""), hashtags_text, post.get("cta", "")) if part]
    return len(" ".join(parts))


def is_cta_repeated_in_content(post: dict[str, Any], preferred_ctas: list[str]) -> bool:
    """Return True if the post's own CTA or a brand preferred CTA appears inside `content`."""
    content_low = (post.get("content") or "").lower()
    if not content_low:
        return False
    candidates = [c.strip().lower().rstrip(".!?") for c in preferred_ctas if c and c.strip()]
    own_cta = (post.get("cta") or "").strip().lower().rstrip(".!?")
    if own_cta and len(own_cta) >= 6:
        candidates.append(own_cta)
    return any(cand in content_low for cand in candidates)


def count_near_duplicates(posts: list[dict[str, Any]], threshold: float = 0.75) -> int:
    """Count unordered post pairs within one run whose `content` similarity >= threshold."""
    pairs = 0
    contents = [(p.get("content") or "").lower().strip() for p in posts]
    for i in range(len(contents)):
        for j in range(i + 1, len(contents)):
            if not contents[i] or not contents[j]:
                continue
            if difflib.SequenceMatcher(None, contents[i], contents[j]).ratio() >= threshold:
                pairs += 1
    return pairs


def count_avoid_word_hits(posts: list[dict[str, Any]], avoid_words: list[str]) -> int:
    """Count case-insensitive word-boundary avoid-word hits across posts."""
    hits = 0
    for post in posts:
        text = " ".join(
            [
                post.get("content", ""),
                post.get("cta", ""),
                " ".join(post.get("hashtags", [])),
            ]
        ).lower()
        for word in avoid_words:
            cleaned = word.strip().lower()
            if cleaned and re.search(rf"\b{re.escape(cleaned)}\b", text):
                hits += 1
    return hits


def compute_run_code_metrics(
    run_data: dict[str, Any],
    *,
    brand_profile: dict[str, Any],
    seeded_texts: list[str],
    other_brand_terms: tuple[str, ...],
    blog_text: str,
) -> dict[str, Any]:
    """Compute all deterministic Stop 3 metrics for a single saved run dict."""
    posts: list[dict[str, Any]] = run_data.get("posts", [])
    counts = Counter(p.get("platform") for p in posts)
    dist_ok = all(counts.get(p, 0) == req for p, req in REQUIRED_PLATFORM_COUNTS.items())

    x_lengths = [x_combined_length(p) for p in posts if p.get("platform") == "X"]
    x_over_280 = sum(1 for ln in x_lengths if ln > 280)

    avoid_hits = count_avoid_word_hits(posts, brand_profile["avoid_words"])

    blog_nums = _extract_numbers(blog_text)
    extra_num_posts = 0
    copied_posts = 0
    cta_repeated_posts = 0
    hashtag_counts: list[int] = []
    cross_brand_posts = 0

    for post in posts:
        hashtags = post.get("hashtags", []) or []
        hashtag_counts.append(len(hashtags))
        h_text = " ".join(f"#{t.lstrip('#')}" for t in hashtags if str(t).strip())
        full_text = f"{post.get('content', '')} {post.get('cta', '')} {h_text}"

        if _extract_numbers(full_text) - blog_nums:
            extra_num_posts += 1
        if seeded_texts and _has_copied_ngram(
            f"{post.get('content', '')} {post.get('cta', '')}", seeded_texts, n=8
        ):
            copied_posts += 1
        if is_cta_repeated_in_content(post, brand_profile["preferred_cta"]):
            cta_repeated_posts += 1
        low = full_text.lower()
        if any(term in low for term in other_brand_terms):
            cross_brand_posts += 1

    near_dups = count_near_duplicates(posts, threshold=0.75)

    return {
        "label": run_data.get("label", ""),
        "brand_id": run_data.get("brand_id", ""),
        "condition": run_data.get("condition", ""),
        "blog_index": run_data.get("blog_index"),
        "dist_ok": dist_ok,
        "x_max_len": max(x_lengths) if x_lengths else 0,
        "x_over_280": x_over_280,
        "avoid_hits": avoid_hits,
        "extra_num_posts": extra_num_posts,
        "copied_posts_8w": copied_posts,
        "cta_repeated_posts": cta_repeated_posts,
        "avg_hashtags": round(sum(hashtag_counts) / len(hashtag_counts), 2) if hashtag_counts else 0.0,
        "near_dup_pairs": near_dups,
        "cross_brand_posts": cross_brand_posts,
    }


def evaluate_results_dir(results_dir: Path) -> dict[str, Any]:
    brand_map: dict[str, dict[str, Any]] = {}
    seeded_map: dict[str, list[str]] = {}
    for b in EVAL_BRANDS:
        bid = b["brand_id"]
        brand_map[bid] = {
            "avoid_words": list(b["profile"].avoid_words),
            "preferred_cta": list(b["profile"].preferred_cta),
        }
        texts = [b["profile"].guidelines or ""]
        texts.extend(p.content for p in b["previous_posts"])
        texts.extend(ap[3] for ap in b["approved_posts"])
        seeded_map[bid] = [t for t in texts if t.strip()]

    per_run: list[dict[str, Any]] = []
    for path in sorted(results_dir.glob("eval-brand-*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if "error" in data or not isinstance(data.get("posts"), list):
            continue
        bid = data["brand_id"]
        other_bid = "eval-brand-b" if bid == "eval-brand-a" else "eval-brand-a"
        blog = EVAL_BLOGS[int(data["blog_index"]) - 1]
        per_run.append(
            compute_run_code_metrics(
                data,
                brand_profile=brand_map[bid],
                seeded_texts=seeded_map[bid],
                other_brand_terms=STRICT_BRAND_TERMS[other_bid],
                blog_text=f"{blog.title} {blog.content}",
            )
        )

    summary: dict[str, dict[str, Any]] = {}
    for cond in ("A_no_context", "B_rag"):
        rows = [r for r in per_run if r["condition"] == cond]
        if not rows:
            continue
        n = len(rows)
        summary[cond] = {
            "runs": n,
            "dist_ok": f"{sum(1 for r in rows if r['dist_ok'])}/{n}",
            "x_over_280_total": sum(r["x_over_280"] for r in rows),
            "x_max_len": max(r["x_max_len"] for r in rows),
            "avoid_hits_total": sum(r["avoid_hits"] for r in rows),
            "extra_num_posts_avg": round(sum(r["extra_num_posts"] for r in rows) / n, 2),
            "copied_posts_8w_avg": round(sum(r["copied_posts_8w"] for r in rows) / n, 2),
            "cta_repeated_posts_avg": round(sum(r["cta_repeated_posts"] for r in rows) / n, 2),
            "avg_hashtags": round(sum(r["avg_hashtags"] for r in rows) / n, 2),
            "near_dup_pairs_total": sum(r["near_dup_pairs"] for r in rows),
            "cross_brand_posts_total": sum(r["cross_brand_posts"] for r in rows),
        }

    out = {"results_dir": str(results_dir), "summary": summary, "per_run": per_run}
    out_path = results_dir / "code_metrics.json"
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Compute Stop 3 code metrics (0 API calls).")
    parser.add_argument(
        "--results-dir",
        default=str(Path(__file__).resolve().parent / "results" / "rag-ab"),
        help="Directory containing eval-brand-*.json run files.",
    )
    args = parser.parse_args()
    result = evaluate_results_dir(Path(args.results_dir))
    print(f"Code metrics for: {result['results_dir']}")
    for cond, vals in result["summary"].items():
        print(
            f"  {cond} (runs={vals['runs']}): dist={vals['dist_ok']} | x>280={vals['x_over_280_total']} (max {vals['x_max_len']}) | "
            f"avoid={vals['avoid_hits_total']} | extra_nums/run={vals['extra_num_posts_avg']} | "
            f"copied_8w/run={vals['copied_posts_8w_avg']} | cta_in_content/run={vals['cta_repeated_posts_avg']} | "
            f"hashtags/post={vals['avg_hashtags']} | near_dups={vals['near_dup_pairs_total']} | cross_brand={vals['cross_brand_posts_total']}"
        )


if __name__ == "__main__":
    main()
