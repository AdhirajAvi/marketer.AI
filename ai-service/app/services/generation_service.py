import re
from google.genai import types

from app.core.config import get_gemini_model, get_genai_client
from app.prompts.generator_prompts import SYSTEM_PROMPT, build_generation_prompt
from app.schemas.blog import BlogInput
from app.schemas.brand import BrandProfile
from app.schemas.post import GeneratedPostsResponse

#LATER THIS CODE USED LIKE MIDDLEWARE !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
def find_avoid_word_violations(
    result: GeneratedPostsResponse, avoid_words: list[str]
) -> list[str]:
    """Return human-readable warnings for any forbidden words found in generated posts."""
    if not avoid_words:
        return []

    violations: list[str] = []
    for idx, post in enumerate(result.posts, start=1):
        combined_text = f"{post.content} {post.cta} {' '.join(post.hashtags)}"
        for word in avoid_words:
            pattern = re.compile(rf"\b{re.escape(word.strip())}\b", re.IGNORECASE)
            if word.strip() and pattern.search(combined_text):
                violations.append(
                    f"Post #{idx} ({post.platform}) contains forbidden phrase: '{word}'"
                )
    return violations
#LATER THIS CODE USED LIKE MIDDLEWARE !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!

def generate_social_posts(
    brand: BrandProfile,
    blog: BlogInput,
    model_name: str | None = None,
) -> GeneratedPostsResponse:
    """Send brand profile and blog content to Gemini and return 10 validated social posts."""
    client = get_genai_client()
    model = model_name or get_gemini_model()
    user_prompt = build_generation_prompt(brand, blog)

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
