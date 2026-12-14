import unittest

from pydantic import ValidationError

from app.prompts.generator_prompts import build_generation_prompt
from app.schemas.blog import BlogInput, BlogSummary
from app.schemas.brand import BrandProfile
from app.schemas.post import GeneratedPostsResponse, SocialPost
from app.services.generation_service import find_avoid_word_violations


def _make_sample_summary() -> BlogSummary:
    return BlogSummary(
        topic="AI in Healthcare",
        mainMessage="AI is improving healthcare efficiency and patient care.",
        keyPoints=["AI-powered diagnosis", "Remote patient monitoring"],
        targetAudience="Healthcare professionals",
        keyTakeaways=["AI supports medical decision-making."],
    )


def _make_posts(counts: dict[str, int]) -> list[SocialPost]:
    posts: list[SocialPost] = []
    for platform, count in counts.items():
        for i in range(count):
            posts.append(
                SocialPost(
                    platform=platform,  # type: ignore[arg-type]
                    content=f"Sample {platform} post #{i + 1} about healthcare AI.",
                    hashtags=["AI", "Healthcare"],
                    cta="Learn More",
                )
            )
    return posts


class TestPhase1SchemasAndHelpers(unittest.TestCase):
    def test_brand_profile_accepts_camel_case_aliases(self) -> None:
        brand = BrandProfile(
            brandName="MediCare AI",
            description="Healthcare technology company.",
            industry="Healthcare Technology",
            targetAudience="Healthcare professionals",
            tone=["Professional", "Informative"],
            writingStyle="Simple English",
            preferredCTA=["Learn More"],
            avoidWords=["Miracle"],
        )
        self.assertEqual(brand.brand_name, "MediCare AI")
        self.assertEqual(brand.avoid_words, ["Miracle"])

    def test_blog_input_rejects_whitespace_only(self) -> None:
        with self.assertRaises(ValidationError):
            BlogInput(title="Valid Title", content="   \n\t  ")

    def test_generated_posts_response_valid_distribution(self) -> None:
        posts = _make_posts({"LinkedIn": 3, "Instagram": 2, "X": 3, "Facebook": 2})
        response = GeneratedPostsResponse(
            blogSummary=_make_sample_summary(),
            posts=posts,
        )
        self.assertEqual(len(response.posts), 10)

    def test_generated_posts_response_rejects_wrong_distribution(self) -> None:
        posts = _make_posts({"LinkedIn": 4, "Instagram": 1, "X": 3, "Facebook": 2})
        with self.assertRaises(ValidationError):
            GeneratedPostsResponse(
                blogSummary=_make_sample_summary(),
                posts=posts,
            )

    def test_generated_posts_response_rejects_wrong_total_count(self) -> None:
        posts = _make_posts({"LinkedIn": 2, "Instagram": 2, "X": 3, "Facebook": 2})
        with self.assertRaises(ValidationError):
            GeneratedPostsResponse(
                blogSummary=_make_sample_summary(),
                posts=posts,
            )

    def test_prompt_builder_includes_brand_and_blog(self) -> None:
        brand = BrandProfile(
            brandName="MediCare AI",
            description="Healthcare AI",
            industry="Healthcare",
            targetAudience="Doctors",
            tone=["Professional"],
            writingStyle="Short sentences",
            preferredCTA=["Learn More"],
            avoidWords=["Miracle"],
        )
        blog = BlogInput(title="AI in Clinics", content="AI helps doctors.")
        prompt = build_generation_prompt(brand, blog)
        self.assertIn("MediCare AI", prompt)
        self.assertIn("Miracle", prompt)
        self.assertIn("AI in Clinics", prompt)

    def test_find_avoid_word_violations(self) -> None:
        posts = _make_posts({"LinkedIn": 3, "Instagram": 2, "X": 3, "Facebook": 2})
        posts[0].content = "This is a MIRACLE tool for doctors."
        response = GeneratedPostsResponse(
            blogSummary=_make_sample_summary(),
            posts=posts,
        )
        violations = find_avoid_word_violations(response, ["Miracle", "Revolutionary"])
        self.assertEqual(len(violations), 1)
        self.assertIn("Miracle", violations[0])


if __name__ == "__main__":
    unittest.main()
