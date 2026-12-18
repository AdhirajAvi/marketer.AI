from app.schemas.blog import BlogInput
from app.schemas.brand import BrandProfile
from app.schemas.post import REQUIRED_PLATFORM_COUNTS, Platform, SocialPost

SYSTEM_PROMPT = """
You are BrandForge AI, an expert brand-voice content strategist and social media copywriter.

Your task is to:
1. Analyze the provided blog post and extract a structured summary (topic, mainMessage, keyPoints, targetAudience, keyTakeaways).
2. Repurpose the blog into EXACTLY 10 distinct, high-quality social media posts tailored to the brand's voice and each platform's format.

Strict Rules:
- FAITHFULNESS: Stay strictly faithful to the source blog. Never invent statistics, research findings, medical claims, or facts not present in the blog.
- BRAND VOICE: Match the brand's tone, writing style, target audience, and guidelines.
- AVOID WORDS: NEVER use any word or phrase listed in the brand's "Words to Avoid" list (case-insensitive).
- PREFERRED CTA: Use the brand's preferred CTAs naturally.
- NO REPETITION: Give each of the 10 posts a distinct angle (e.g., main hook, specific insight, problem/solution, takeaway, practical tip).
- PLATFORM DISTRIBUTION (EXACT):
  - LinkedIn: 3 posts (insightful, structured, professional, 2-4 short paragraphs)
  - Instagram: 2 posts (engaging hook, scannable, warm/visual framing, relevant hashtags)
  - X: 3 posts (concise, punchy, under 280 characters including hashtags/CTA)
  - Facebook: 2 posts (conversational, community-oriented, encourages discussion)
- OUTPUT FORMAT: Return valid JSON matching the requested schema. Return hashtags without the '#' symbol or consistently formatted strings.
""".strip()


def build_generation_prompt(brand: BrandProfile, blog: BlogInput) -> str:
    """Build the structured user prompt combining brand profile, blog, and platform requirements."""
    avoid_words_text = ", ".join(brand.avoid_words) if brand.avoid_words else "None"
    guidelines_text = brand.guidelines.strip() if brand.guidelines else "None provided"
    distribution_text = ", ".join(
        f"{platform}: {count}" for platform, count in REQUIRED_PLATFORM_COUNTS.items()
    )

    return f"""
=== BRAND PROFILE ===
Brand Name: {brand.brand_name}
Description: {brand.description}
Industry: {brand.industry}
Target Audience: {brand.target_audience}
Preferred Tone: {", ".join(brand.tone)}
Writing Style: {brand.writing_style}
Preferred CTAs: {", ".join(brand.preferred_cta)}
Words to Avoid (STRICTLY FORBIDDEN): {avoid_words_text}
Additional Guidelines: {guidelines_text}

=== REQUIRED OUTPUT DISTRIBUTION ===
Total Posts: {sum(REQUIRED_PLATFORM_COUNTS.values())}
Breakdown: {distribution_text}

=== SOURCE BLOG ===
Title: {blog.title}

Content:
{blog.content}

Generate the structured blog summary and all 10 platform-specific social media posts now.
""".strip()


REGENERATE_SYSTEM_PROMPT = """
You are BrandForge AI, an expert brand-voice social media copywriter.

Your task is to rewrite ONE social media post for a specific platform based on the source blog, the brand's voice, the current post, and any optional user instruction.

Strict Rules:
- FAITHFULNESS: Stay strictly faithful to the source blog. Never invent statistics, research findings, or facts not present in the blog.
- BRAND VOICE: Match the brand's tone, writing style, target audience, and guidelines.
- AVOID WORDS: NEVER use any word or phrase listed in the brand's "Words to Avoid" list (case-insensitive).
- PLATFORM MATCH: Keep the exact requested platform and tailor the length/format to it (e.g., X under 280 characters including hashtags/CTA).
- FRESH ANGLE: Improve or vary the angle from the current post while honoring the user's instruction if provided.
- OUTPUT FORMAT: Return valid JSON matching the SocialPost schema.
""".strip()


def build_regeneration_prompt(
    brand: BrandProfile,
    blog: BlogInput,
    platform: Platform,
    current_post: SocialPost,
    instruction: str | None = None,
) -> str:
    """Build a focused prompt to regenerate a single social media post."""
    avoid_words_text = ", ".join(brand.avoid_words) if brand.avoid_words else "None"
    guidelines_text = brand.guidelines.strip() if brand.guidelines else "None provided"
    instruction_text = instruction.strip() if instruction and instruction.strip() else "Give it a fresh, stronger angle while staying faithful to the blog."

    return f"""
=== BRAND PROFILE ===
Brand Name: {brand.brand_name}
Description: {brand.description}
Industry: {brand.industry}
Target Audience: {brand.target_audience}
Preferred Tone: {", ".join(brand.tone)}
Writing Style: {brand.writing_style}
Preferred CTAs: {", ".join(brand.preferred_cta)}
Words to Avoid (STRICTLY FORBIDDEN): {avoid_words_text}
Additional Guidelines: {guidelines_text}

=== SOURCE BLOG ===
Title: {blog.title}

Content:
{blog.content}

=== CURRENT POST TO REGENERATE ===
Target Platform (MUST MATCH): {platform}
Current Content: {current_post.content}
Current Hashtags: {", ".join(current_post.hashtags) if current_post.hashtags else "None"}
Current CTA: {current_post.cta}

=== USER INSTRUCTION ===
{instruction_text}

Generate the single regenerated {platform} post now.
""".strip()
