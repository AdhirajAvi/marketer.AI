import hmac
import logging

from fastapi import APIRouter, Depends, Header, HTTPException
from google.genai.errors import APIError, ServerError
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.core.config import get_gemini_model, get_internal_api_key
from app.schemas.blog import BlogInput
from app.schemas.brand import BrandProfile
from app.schemas.post import GeneratedPostsResponse, Platform, SocialPost
from app.services.generation_service import (
    find_avoid_word_violations,
    find_post_avoid_word_violations,
    generate_social_posts,
    regenerate_social_post,
)

logger = logging.getLogger(__name__)

router = APIRouter()


class GenerateContentRequest(BaseModel):
    """Request body for generating 10 social posts from a brand and blog."""

    brand: BrandProfile
    blog: BlogInput


class GenerateContentResponse(GeneratedPostsResponse):
    """API response extending GeneratedPostsResponse with avoid-word warnings."""

    model_config = ConfigDict(populate_by_name=True)

    avoid_word_violations: list[str] = Field(
        default_factory=list, alias="avoidWordViolations"
    )


class RegeneratePostRequest(BaseModel):
    """Request body for regenerating a single social post."""

    model_config = ConfigDict(populate_by_name=True)

    brand: BrandProfile
    blog: BlogInput
    platform: Platform
    current_post: SocialPost = Field(..., alias="currentPost")
    instruction: str | None = Field(default=None, max_length=500)


class RegeneratePostResponse(BaseModel):
    """API response containing the regenerated post and any avoid-word warnings."""

    model_config = ConfigDict(populate_by_name=True)

    post: SocialPost
    avoid_word_violations: list[str] = Field(
        default_factory=list, alias="avoidWordViolations"
    )


def verify_internal_key(
    x_internal_key: str | None = Header(default=None, alias="X-Internal-Key"),
) -> None:
    """Validate the shared X-Internal-Key header using constant-time comparison."""
    try:
        expected_key = get_internal_api_key()
    except ValueError:
        raise HTTPException(
            status_code=500,
            detail="AI service internal key is not configured.",
        )

    if not x_internal_key or not hmac.compare_digest(x_internal_key, expected_key):
        raise HTTPException(status_code=401, detail="Unauthorized")


def _is_timeout_error(exc: Exception) -> bool:
    if isinstance(exc, TimeoutError):
        return True
    if isinstance(exc, APIError) and getattr(exc, "code", None) in (408, 504):
        return True
    return False


def _is_transient_gemini_error(exc: Exception) -> bool:
    if isinstance(exc, (ServerError, ConnectionError, TimeoutError)):
        return True
    if isinstance(exc, APIError) and getattr(exc, "code", None) in (429, 500, 502, 503, 504):
        return True
    return False


def _run_with_single_retry(operation):
    """Execute a blocking Gemini operation with at most one retry on transient failures."""
    for attempt in range(2):
        try:
            return operation()
        except (ValidationError, RuntimeError) as exc:
            # Invalid or empty LLM output should not be retried as a transient error
            logger.warning("Invalid LLM output during generation: %s", type(exc).__name__)
            raise HTTPException(
                status_code=502,
                detail="AI model returned an invalid response format.",
            )
        except ValueError as exc:
            logger.error("AI service configuration error: %s", type(exc).__name__)
            raise HTTPException(
                status_code=502,
                detail="AI service is not properly configured.",
            )
        except Exception as exc:
            if attempt == 0 and _is_transient_gemini_error(exc):
                logger.warning("Transient Gemini failure (%s), retrying once.", type(exc).__name__)
                continue
            if _is_timeout_error(exc):
                logger.warning("Gemini request timed out: %s", type(exc).__name__)
                raise HTTPException(
                    status_code=504,
                    detail="AI generation timed out. Please try again.",
                )
            logger.error("Gemini generation failed: %s", type(exc).__name__)
            raise HTTPException(
                status_code=502,
                detail="AI generation service failed. Please try again.",
            )

    raise HTTPException(
        status_code=502,
        detail="AI generation service failed. Please try again.",
    )


@router.get("/health")
def health_check() -> dict[str, str]:
    """Public health check returning service status and configured model name."""
    return {
        "status": "ok",
        "model": get_gemini_model(),
    }


# Plain `def` so FastAPI runs the blocking Gemini SDK call in a worker threadpool
# instead of blocking the async event loop.
@router.post("/generate-content", response_model=GenerateContentResponse)
def generate_content(
    payload: GenerateContentRequest,
    _: None = Depends(verify_internal_key),
) -> GenerateContentResponse:
    """Generate 10 platform-specific social posts for a validated brand and blog."""
    result = _run_with_single_retry(
        lambda: generate_social_posts(payload.brand, payload.blog)
    )
    violations = find_avoid_word_violations(result, payload.brand.avoid_words)

    return GenerateContentResponse(
        blogSummary=result.blog_summary,
        posts=result.posts,
        avoidWordViolations=violations,
    )


@router.post("/regenerate-post", response_model=RegeneratePostResponse)
def regenerate_post(
    payload: RegeneratePostRequest,
    _: None = Depends(verify_internal_key),
) -> RegeneratePostResponse:
    """Regenerate a single social post for the same platform."""
    if payload.current_post.platform != payload.platform:
        raise HTTPException(
            status_code=422,
            detail="currentPost.platform must match the requested platform.",
        )

    regenerated = _run_with_single_retry(
        lambda: regenerate_social_post(
            payload.brand,
            payload.blog,
            payload.platform,
            payload.current_post,
            payload.instruction,
        )
    )
    violations = find_post_avoid_word_violations(
        regenerated, payload.brand.avoid_words, label="Regenerated post"
    )

    return RegeneratePostResponse(
        post=regenerated,
        avoidWordViolations=violations,
    )
