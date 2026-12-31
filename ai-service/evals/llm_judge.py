"""Stop 5: Blinded LLM judge for BrandForge AI evaluation (1 call per run).

Evaluates the 16 saved run JSONs in `ai-service/evals/results/rag-ab/` using a
different Gemini model than the generator (`gemini-3.5-flash-lite`), with:
- Structured Pydantic output (`RunJudgment`) and low temperature (0.1)
- Blinded prompt (judge never sees A_no_context vs B_rag)
- Per-post claim list + supported/unsupported (faithfulness = supported / total)
- Per-post answer_relevance (1-5), platform_fit (1-5), brand_voice (1-5), clarity (1-5)
- Per-run key_point coverage and repetition (1-5)
- Generates 10 shuffled blind posts for human rating (`blind_human_sample.md`)
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path
from typing import Any

from google.genai import types
from pydantic import BaseModel, Field

AI_SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(AI_SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(AI_SERVICE_ROOT))

from app.core.config import get_genai_client
from app.prompts.generator_prompts import PLATFORM_STYLE_SPECS
from evals.run_rag_ab import EVAL_BLOGS, EVAL_BRANDS

RESULTS_DIR = Path(__file__).resolve().parent / "results" / "rag-ab"
JUDGE_DIR = RESULTS_DIR / "judge"

BLOG_KEY_POINTS: dict[int, list[str]] = {
    1: [
        "Teams lose time in the gaps between steps during messy hand-offs, not during deep work.",
        "Scheduling another status call usually replaces one interruption with several smaller ones.",
        "Standardize the hand-off artifact (same core questions in the same order) rather than making it longer.",
        "A plain checklist should cover: what changed, what decision is needed, and what happens if no one responds before tomorrow (removing unused optional fields).",
        "Keep status next to the work in one canonical home instead of copying updates across tools.",
        "Pilot the template in one team first and refine labels; written hand-offs preserve live meetings for judgment and trade-offs.",
    ],
    2: [
        "Targeted adjustments inside existing routines usually deliver faster relief with lower risk than sweeping rewrites.",
        "2025 survey of 180 mid-sized teams: 68% shipped incremental tweaks within 14 days vs. 21% for full platform replacements.",
        "Sweeping overhauls cause adoption friction and workarounds, while trimming redundant steps respects muscle memory.",
        "Focusing on the single slowest bottleneck cut average hand-off wait times from 46 hours to 19 hours (without a six-month migration).",
        "Small quarterly experiments kept tooling rework costs under 12% of the annual operations budget.",
        "Cadence: pick one metric and one bottleneck per month, test a narrow fix for 30 days, and keep only changes that hold up under real workload.",
    ],
}


class ClaimCheck(BaseModel):
    claim: str = Field(..., description="One concrete factual claim made in the post.")
    supported: bool = Field(..., description="True if directly supported by the source blog, else False.")


class PostJudgment(BaseModel):
    post_index: int = Field(..., ge=0, le=9)
    claims: list[ClaimCheck] = Field(default_factory=list)
    answer_relevance: int = Field(..., ge=1, le=5)
    platform_fit: int = Field(..., ge=1, le=5)
    brand_voice: int = Field(..., ge=1, le=5)
    clarity: int = Field(..., ge=1, le=5)


class RunJudgment(BaseModel):
    posts: list[PostJudgment]
    key_points_covered: list[bool]
    repetition_score: int = Field(..., ge=1, le=5, description="5 = very distinct angles, 1 = heavily repetitive")


def _resolve_judge_model(client, requested: str | None) -> str:
    if requested:
        return requested
    available = [m.name.replace("models/", "") for m in client.models.list()]
    for candidate in (
        "gemini-3.1-flash-lite",
        "gemini-3.1-flash-lite-preview",
        "gemini-3.1-flash",
        "gemini-2.5-flash",
    ):
        if candidate in available:
            return candidate
    matches = [m for m in available if "3.1" in m and "lite" in m]
    if matches:
        return matches[0]
    raise RuntimeError(f"Could not find Gemini 3.1 Flash-Lite in available models: {available[:20]}")


def _build_judge_prompt(run_data: dict[str, Any], brand_entry: dict[str, Any], blog_idx: int) -> str:
    profile = brand_entry["profile"]
    blog = EVAL_BLOGS[blog_idx - 1]
    key_points = BLOG_KEY_POINTS[blog_idx]

    examples_lines = []
    for p in brand_entry["previous_posts"][:6]:
        examples_lines.append(f"- [{p.platform}] {p.content}")
    for _c, _pid, plat, content in brand_entry["approved_posts"]:
        examples_lines.append(f"- [{plat}] {content}")

    posts_lines = []
    for idx, p in enumerate(run_data["posts"]):
        tags = " ".join(f"#{t.lstrip('#')}" for t in p.get("hashtags", []) if str(t).strip())
        posts_lines.append(
            f"Post {idx} ({p['platform']}):\n"
            f"Content: {p['content']}\n"
            f"Hashtags: {tags or '(none)'}\n"
            f"CTA: {p.get('cta', '')}"
        )

    kp_lines = "\n".join(f"{i}. {kp}" for i, kp in enumerate(key_points))
    spec_lines = "\n".join(f"- {plat}: {spec}" for plat, spec in PLATFORM_STYLE_SPECS.items())

    return f"""You are a strict, impartial content evaluation judge.
Score the 10 generated social media posts below against the SOURCE BLOG, BRAND VOICE, and PLATFORM SPECS.

Rubric (integers 1 to 5):
- answer_relevance: 1 = off-topic, 5 = tightly grounded in the blog's message and useful.
- platform_fit: 1 = wrong length/style for the platform, 5 = natural format for that platform (X combined length <= 280 chars).
- brand_voice: 1 = ignores tone/guidelines/examples, 5 = strongly matches the brand's tone, style, emoji/punctuation rules, and sample posts.
- clarity: 1 = confusing or wordy, 5 = crisp, readable, well-structured.
- repetition_score (run-level): 1 = posts repeat the same angle/phrasing, 5 = 10 distinct angles.

Faithfulness:
- For EACH post, list its concrete factual claims (numbers, stats, causal claims, facts) and set `supported=true` only if directly supported by the source blog. Note: converting spelled-out numbers (e.g. "six-month" -> "6-month") counts as supported. If a post makes no factual claims, return an empty claims list.

Key Points:
- Return `key_points_covered` as a boolean list of EXACT length {len(key_points)}, one per numbered key point below (true if clearly covered by at least one post in the run).

=== BRAND VOICE REFERENCE ===
Brand Name: {profile.brand_name}
Tone: {", ".join(profile.tone)}
Writing Style: {profile.writing_style}
Preferred CTAs: {", ".join(profile.preferred_cta)}
Avoid Words: {", ".join(profile.avoid_words)}
Guidelines: {profile.guidelines}
Sample Brand Posts:
{chr(10).join(examples_lines)}

=== PLATFORM SPECS ===
{spec_lines}

=== SOURCE BLOG ===
Title: {blog.title}
Content:
{blog.content}

=== KEY POINTS ({len(key_points)}) ===
{kp_lines}

=== GENERATED POSTS TO SCORE (0..9) ===
{chr(10).join(posts_lines)}

Return valid JSON matching RunJudgment with exactly {len(run_data["posts"])} post judgments (post_index 0..9) and {len(key_points)} key_points_covered booleans.
"""


def _faithfulness_score(claims: list[dict[str, Any]]) -> float | None:
    if not claims:
        return None
    supported = sum(1 for c in claims if c.get("supported"))
    return supported / len(claims)


def _generate_human_blind_sample(results_dir: Path, judgments: dict[str, dict[str, Any]]) -> None:
    rng = random.Random(2026)
    candidates_a: list[dict[str, Any]] = []
    candidates_b: list[dict[str, Any]] = []

    for path in sorted(results_dir.glob("eval-brand-*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if "error" in data or data["label"] not in judgments:
            continue
        j_posts = {p["post_index"]: p for p in judgments[data["label"]]["judgment"]["posts"]}
        for idx, post in enumerate(data["posts"]):
            if idx not in j_posts:
                continue
            item = {
                "label": data["label"],
                "brand_id": data["brand_id"],
                "condition": data["condition"],
                "blog_index": data["blog_index"],
                "post_index": idx,
                "post": post,
                "judge": j_posts[idx],
            }
            if data["condition"] == "A_no_context":
                candidates_a.append(item)
            else:
                candidates_b.append(item)

    chosen = rng.sample(candidates_a, 5) + rng.sample(candidates_b, 5)
    rng.shuffle(chosen)

    key_map = []
    md_lines = [
        "# Blind Human Rating Sheet (10 Shuffled Posts)",
        "",
        "Rate each post **1–5** on: `relevance`, `platform_fit`, `brand_voice`, `clarity` (and `faithful`: yes/no). Reply with e.g. `H01: 5/4/5/4/yes`.",
        "",
    ]
    for i, item in enumerate(chosen, start=1):
        hid = f"H{i:02d}"
        p = item["post"]
        tags = " ".join(f"#{t.lstrip('#')}" for t in p.get("hashtags", []) if str(t).strip())
        md_lines.extend([
            f"## {hid} — `{item['brand_id']}` | Blog {item['blog_index']} | **{p['platform']}**",
            "",
            p["content"].strip(),
            "",
            f"- **Hashtags:** {tags or '(none)'}",
            f"- **CTA:** {p.get('cta', '').strip()}",
            "",
        ])
        key_map.append({
            "human_id": hid,
            "label": item["label"],
            "condition": item["condition"],
            "brand_id": item["brand_id"],
            "blog_index": item["blog_index"],
            "post_index": item["post_index"],
            "platform": p["platform"],
            "judge": item["judge"],
        })

    (results_dir / "blind_human_sample.md").write_text("\n".join(md_lines), encoding="utf-8")
    (results_dir / "blind_human_key.json").write_text(json.dumps(key_map, indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Stop 5 blinded LLM judge.")
    parser.add_argument("--model", default=None, help="Explicit judge model ID (auto-detects Gemini 3.1 Flash-Lite if omitted).")
    parser.add_argument("--results-dir", default=str(RESULTS_DIR), help="Folder containing eval-brand-*.json run files and where judge outputs are written.")
    parser.add_argument("--list-models", action="store_true", help="List available Gemini models and exit.")
    args = parser.parse_args()

    results_dir = Path(args.results_dir)
    judge_dir = results_dir / "judge"

    client = get_genai_client()
    if args.list_models:
        names = sorted(m.name.replace("models/", "") for m in client.models.list())
        print("\n".join(names))
        return

    judge_model = _resolve_judge_model(client, args.model)
    print(f"Using judge model: {judge_model}")
    print(f"Results dir: {results_dir}")

    judge_dir.mkdir(parents=True, exist_ok=True)
    brand_map = {b["brand_id"]: b for b in EVAL_BRANDS}

    run_paths = sorted(results_dir.glob("eval-brand-*.json"))
    judgments: dict[str, dict[str, Any]] = {}

    for path in run_paths:
        data = json.loads(path.read_text(encoding="utf-8"))
        if "error" in data or not isinstance(data.get("posts"), list):
            continue
        label = data["label"]
        out_file = judge_dir / f"{label}.judge.json"
        if out_file.exists():
            cached = json.loads(out_file.read_text(encoding="utf-8"))
            if "judgment" in cached:
                judgments[label] = cached
                print(f"Skipping {label} (cached).")
                continue

        prompt = _build_judge_prompt(data, brand_map[data["brand_id"]], int(data["blog_index"]))
        print(f"Judging {label}...")
        last_exc: Exception | None = None
        raw_text = ""
        for attempt in range(3):
            try:
                resp = client.models.generate_content(
                    model=judge_model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=0.1,
                        response_mime_type="application/json",
                        response_schema=RunJudgment,
                    ),
                )
                raw_text = resp.text or ""
                parsed = RunJudgment.model_validate_json(raw_text)
                record = {
                    "label": label,
                    "brand_id": data["brand_id"],
                    "condition": data["condition"],
                    "blog_index": data["blog_index"],
                    "judge_model": judge_model,
                    "judgment": parsed.model_dump(),
                }
                out_file.write_text(json.dumps(record, indent=2), encoding="utf-8")
                judgments[label] = record
                last_exc = None
                break
            except Exception as exc:
                last_exc = exc
                if attempt < 2 and any(code in str(exc) for code in ("429", "500", "502", "503", "504")):
                    delay = 15 * (attempt + 1)
                    print(f"  Retry {attempt+1}/2 in {delay}s ({type(exc).__name__})")
                    time.sleep(delay)
                    continue
                break
        if last_exc is not None:
            print(f"  FAILED {label}: {type(last_exc).__name__}: {str(last_exc)[:200]}")
        time.sleep(6)

    # Aggregate results by condition
    summary: dict[str, Any] = {}
    for cond in ("A_no_context", "B_rag"):
        rows = [v for v in judgments.values() if v["condition"] == cond]
        if not rows:
            continue
        post_scores = [p for r in rows for p in r["judgment"]["posts"]]
        faith_vals = [f for p in post_scores if (f := _faithfulness_score(p["claims"])) is not None]
        kp_vals = [
            sum(1 for x in r["judgment"]["key_points_covered"] if x) / max(len(r["judgment"]["key_points_covered"]), 1)
            for r in rows
        ]
        rep_vals = [r["judgment"]["repetition_score"] for r in rows]
        summary[cond] = {
            "runs": len(rows),
            "posts": len(post_scores),
            "faithfulness_posts_with_claims": len(faith_vals),
            "faithfulness_avg": round(sum(faith_vals) / len(faith_vals), 3) if faith_vals else None,
            "answer_relevance_avg": round(sum(p["answer_relevance"] for p in post_scores) / len(post_scores), 2),
            "platform_fit_avg": round(sum(p["platform_fit"] for p in post_scores) / len(post_scores), 2),
            "brand_voice_avg": round(sum(p["brand_voice"] for p in post_scores) / len(post_scores), 2),
            "clarity_avg": round(sum(p["clarity"] for p in post_scores) / len(post_scores), 2),
            "key_point_coverage_avg": round(sum(kp_vals) / len(kp_vals), 3),
            "repetition_score_avg": round(sum(rep_vals) / len(rep_vals), 2),
        }

    (results_dir / "judge_summary.json").write_text(
        json.dumps({"judge_model": judge_model, "summary": summary}, indent=2), encoding="utf-8"
    )
    _generate_human_blind_sample(results_dir, judgments)

    print("\n=== JUDGE SUMMARY ===")
    print(json.dumps({"judge_model": judge_model, "summary": summary}, indent=2))
    print(f"Wrote {results_dir / 'blind_human_sample.md'}")


if __name__ == "__main__":
    main()
