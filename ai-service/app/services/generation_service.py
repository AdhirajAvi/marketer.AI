import re
from google.genai import types

from app.core.config import get_gemini_model, get_genai_client
from app.prompts.generator_prompts import (
    REGENERATE_SYSTEM_PROMPT,
    SYSTEM_PROMPT,
    build_generation_prompt,
    build_regeneration_prompt,
)
from app.schemas.blog import BlogInput
from app.schemas.brand import BrandProfile
from app.schemas.post import GeneratedPostsResponse, Platform, SocialPost
from app.schemas.rag import BrandContext


def find_post_avoid_word_violations(
    post: SocialPost, avoid_words: list[str], label: str = ""
) -> list[str]:
    """Return human-readable warnings for any forbidden words found in a single post."""
    if not avoid_words:
        return []

    prefix = f"{label} " if label else ""
    combined_text = f"{post.content} {post.cta} {' '.join(post.hashtags)}"
    violations: list[str] = []

    for word in avoid_words:
        cleaned = word.strip()
        if not cleaned:
            continue
        pattern = re.compile(rf"\b{re.escape(cleaned)}\b", re.IGNORECASE)
        if pattern.search(combined_text):
            violations.append(
                f"{prefix}({post.platform}) contains forbidden phrase: '{word}'"
            )
    return violations


#LATER THIS CODE USED LIKE MIDDLEWARE !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
def find_avoid_word_violations(
    result: GeneratedPostsResponse, avoid_words: list[str]
) -> list[str]:
    """Return human-readable warnings for any forbidden words found in generated posts."""
    if not avoid_words:
        return []

    violations: list[str] = []
    for idx, post in enumerate(result.posts, start=1):
        violations.extend(
            find_post_avoid_word_violations(post, avoid_words, label=f"Post #{idx}")
        )
    return violations
#LATER THIS CODE USED LIKE MIDDLEWARE !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!

def generate_social_posts(
    brand: BrandProfile,
    blog: BlogInput,
    model_name: str | None = None,
    brand_context: BrandContext | None = None,
) -> GeneratedPostsResponse:
    """Send brand profile and blog content to Gemini and return 10 validated social posts."""
    client = get_genai_client()
    model = model_name or get_gemini_model()
    user_prompt = build_generation_prompt(brand, blog, brand_context=brand_context)

    response = client.models.generate_content(
        model=model,
        contents=[
            {
                "role": "user",
                "parts": [{"text": user_prompt}],
            }
        ],
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=GeneratedPostsResponse,
        ),
    )

    if not response.text:
        raise RuntimeError("Gemini returned an empty response.")

    return GeneratedPostsResponse.model_validate_json(response.text)


def regenerate_social_post(
    brand: BrandProfile,
    blog: BlogInput,
    platform: Platform,
    current_post: SocialPost,
    instruction: str | None = None,
    model_name: str | None = None,
    brand_context: BrandContext | None = None,
) -> SocialPost:
    """Regenerate a single social media post for the requested platform."""
    client = get_genai_client()
    model = model_name or get_gemini_model()
    user_prompt = build_regeneration_prompt(
        brand,
        blog,
        platform,
        current_post,
        instruction,
        brand_context=brand_context,
    )

    response = client.models.generate_content(
        model=model,
        contents=[
            {
                "role": "user",
                "parts": [{"text": user_prompt}],
            }
        ],
        config=types.GenerateContentConfig(
            system_instruction=REGENERATE_SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=SocialPost,
        ),
    )

    if not response.text:
        raise RuntimeError("Gemini returned an empty response.")

    regenerated = SocialPost.model_validate_json(response.text)
    if regenerated.platform != platform:
        raise RuntimeError(
            f"Platform mismatch: expected {platform}, got {regenerated.platform}."
        )
    return regenerated
