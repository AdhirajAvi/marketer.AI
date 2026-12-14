import argparse
import json
from collections import Counter
from pathlib import Path

from pydantic import ValidationError

from app.schemas.blog import BlogInput
from app.schemas.brand import BrandProfile
from app.services.generation_service import (
    find_avoid_word_violations,
    generate_social_posts,
)

SAMPLE_BRAND = BrandProfile(
    brandName="MediCare AI",
    description="An AI-powered healthcare technology company.",
    industry="Healthcare Technology",
    targetAudience="Healthcare professionals and patients",
    tone=["Professional", "Trustworthy", "Informative"],
    writingStyle="Simple English with short sentences",
    preferredCTA=["Learn More", "Book a Demo"],
    avoidWords=["Revolutionary", "Miracle", "Guaranteed Results"],
    guidelines="Keep medical communication clear, empathetic, and evidence-grounded.",
)

SAMPLE_BLOG = BlogInput(
    title="10 Ways AI Is Transforming Healthcare",
    content=(
        "Artificial intelligence is steadily improving healthcare efficiency and patient care. "
        "Hospitals and clinics are adopting AI-powered diagnosis tools to help clinicians "
        "review complex symptoms faster and reduce administrative bottlenecks.\n\n"
        "In medical imaging, machine learning models assist radiologists by flagging subtle "
        "patterns in X-rays and MRI scans. Remote patient monitoring devices also use AI to "
        "track vital signs in real time, alerting care teams early when a patient's condition "
        "changes.\n\n"
        "Beyond diagnostics, AI supports personalized treatment planning by analyzing "
        "patient histories alongside clinical guidelines. Rather than replacing doctors, "
        "these tools act as reliable assistants that give healthcare professionals more time "
        "to focus on direct patient care."
    ),
)


def load_json_model(path: Path, model_cls):
    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)
    return model_cls.model_validate(data)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="BrandForge AI - Phase 1: Blog to 10 Social Media Posts"
    )
    parser.add_argument(
        "--brand-file", type=Path, help="Path to a JSON file matching BrandProfile"
    )
    parser.add_argument(
        "--blog-file", type=Path, help="Path to a JSON file matching BlogInput"
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        help="Optional path to save the validated JSON output",
    )
    args = parser.parse_args()

    try:
        brand = (
            load_json_model(args.brand_file, BrandProfile)
            if args.brand_file
            else SAMPLE_BRAND
        )
        blog = (
            load_json_model(args.blog_file, BlogInput)
            if args.blog_file
            else SAMPLE_BLOG
        )

        print(f"Generating 10 social posts for brand: {brand.brand_name}")
        print(f"Blog title: {blog.title}\n")

        result = generate_social_posts(brand, blog)

        print("=== BLOG SUMMARY ===")
        print(f"Topic: {result.blog_summary.topic}")
        print(f"Main Message: {result.blog_summary.main_message}")
        print(f"Target Audience: {result.blog_summary.target_audience}")
        print("Key Points:")
        for point in result.blog_summary.key_points:
            print(f"  - {point}")
        print("Key Takeaways:")
        for takeaway in result.blog_summary.key_takeaways:
            print(f"  - {takeaway}")

        print("\n=== GENERATED SOCIAL MEDIA POSTS ===")
        for idx, post in enumerate(result.posts, start=1):
            hashtags_str = " ".join(
                f"#{tag.lstrip('#')}" for tag in post.hashtags
            )
            print(f"\n[{idx}/10] Platform: {post.platform}")
            print(f"Content:\n{post.content}")
            print(f"Hashtags: {hashtags_str}")
            print(f"CTA: {post.cta}")

        counts = Counter(post.platform for post in result.posts)
        print("\n=== PLATFORM DISTRIBUTION ===")
        for platform, count in counts.items():
            print(f"  {platform}: {count}")

        violations = find_avoid_word_violations(result, brand.avoid_words)
        if violations:
            print("\n=== AVOID-WORD WARNINGS ===")
            for warning in violations:
                print(f"  - {warning}")
        else:
            print("\nAvoid-word check: PASSED (no forbidden phrases detected).")

        if args.output_json:
            args.output_json.write_text(
                result.model_dump_json(indent=2, by_alias=True), encoding="utf-8"
            )
            print(f"\nSaved JSON output to {args.output_json}")

    except (ValueError, ValidationError, RuntimeError) as exc:
        print(f"Error: {exc}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
