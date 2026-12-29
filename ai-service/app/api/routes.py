import hmac
import logging

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from google.genai.errors import APIError, ServerError
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app.core.config import get_gemini_model, get_internal_api_key
from app.rag.approved_posts import index_approved_post as index_approved_post_vector
from app.rag.ingestion import delete_brand_data as delete_brand_vectors
from app.rag.ingestion import ingest_brand_data as ingest_brand_vectors
from app.rag.retrieval import retrieve_brand_context
from app.rag.vector_store import is_qdrant_reachable
from app.schemas.blog import BlogInput
from app.schemas.brand import BrandProfile
from app.schemas.post import (
    REQUIRED_PLATFORM_COUNTS,
    GeneratedPostsResponse,
    Platform,
    SocialPost,
)
from app.schemas.rag import (
    BrandContext,
    DeleteBrandDataQuery,
    DeleteBrandDataResponse,
    IndexApprovedPostRequest,
    IndexApprovedPostResponse,
    IngestRequest,
    IngestResponse,
)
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

    model_config = ConfigDict(populate_by_name=True)

    brand_id: str = Field(..., alias="brandId", min_length=1)
    brand: BrandProfile
    blog: BlogInput

    @field_validator("brand_id")
    @classmethod
    def brand_id_must_not_be_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("brandId must not be empty or whitespace.")
        return cleaned


class GenerateContentResponse(GeneratedPostsResponse):
    """API response extending GeneratedPostsResponse with avoid-word warnings."""

    model_config = ConfigDict(populate_by_name=True)

    avoid_word_violations: list[str] = Field(
        default_factory=list, alias="avoidWordViolations"
    )


class RegeneratePostRequest(BaseModel):
    """Request body for regenerating a single social post."""

    model_config = ConfigDict(populate_by_name=True)

    brand_id: str = Field(..., alias="brandId", min_length=1)
    brand: BrandProfile
    blog: BlogInput
    platform: Platform
    current_post: SocialPost = Field(..., alias="currentPost")
    instruction: str | None = Field(default=None, max_length=500)

    @field_validator("brand_id")
    @classmethod
    def brand_id_must_not_be_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("brandId must not be empty or whitespace.")
        return cleaned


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

# nn!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
    if not x_internal_key or not hmac.compare_digest(x_internal_key, expected_key):
        raise HTTPException(status_code=401, detail="Unauthorized")
# nn!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!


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
    """Public health check returning service status, model name, and Qdrant reachability."""
    return {
        "status": "ok",
        "model": get_gemini_model(),
        "qdrant": "ok" if is_qdrant_reachable() else "unavailable",
    }


def _safe_retrieve_brand_context(
    brand_id: str,
    blog_title: str,
    blog_text: str,
    platforms: list[Platform],
) -> BrandContext:
    """Retrieve brand context for generation, mapping RAG errors to a safe 502."""
    try:
        return retrieve_brand_context(
            brand_id=brand_id,
            blog_title=blog_title,
            blog_text=blog_text,
            platforms=platforms,
        )
    except Exception as exc:
        logger.warning("Brand context retrieval failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=502,
            detail="Failed to retrieve brand context. Please try again.",
        )


# Plain `def` so FastAPI runs the blocking Gemini SDK call in a worker threadpool
# instead of blocking the async event loop.
@router.post("/generate-content", response_model=GenerateContentResponse)
def generate_content(
    payload: GenerateContentRequest,
    _: None = Depends(verify_internal_key),
) -> GenerateContentResponse:
    """Generate 10 platform-specific social posts for a validated brand and blog."""
    brand_context = _safe_retrieve_brand_context(
        brand_id=payload.brand_id,
        blog_title=payload.blog.title,
        blog_text=payload.blog.content,
        platforms=list(REQUIRED_PLATFORM_COUNTS.keys()),
    )
    result = _run_with_single_retry(
        lambda: generate_social_posts(
            payload.brand, payload.blog, brand_context=brand_context
        )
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

    brand_context = _safe_retrieve_brand_context(
        brand_id=payload.brand_id,
        blog_title=payload.blog.title,
        blog_text=payload.blog.content,
        platforms=[payload.platform],
    )
    regenerated = _run_with_single_retry(
        lambda: regenerate_social_post(
            payload.brand,
            payload.blog,
            payload.platform,
            payload.current_post,
            payload.instruction,
            brand_context=brand_context,
        )
    )
    violations = find_post_avoid_word_violations(
        regenerated, payload.brand.avoid_words, label="Regenerated post"
    )

    return RegeneratePostResponse(
        post=regenerated,
        avoidWordViolations=violations,
    )


@router.post("/ingest-brand-data", response_model=IngestResponse)
def ingest_brand_data(
    payload: IngestRequest,
    _: None = Depends(verify_internal_key),
) -> IngestResponse:
    """Idempotently ingest brand guidelines and previous posts into Qdrant."""
    try:
        guideline_chunks, post_chunks = ingest_brand_vectors(
            brand_id=payload.brand_id,
            guidelines=payload.guidelines,
            previous_posts=payload.previous_posts,
        )
    except Exception as exc:
        logger.error("Brand data ingestion failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=502,
            detail="Failed to ingest brand data into vector store.",
        )

    return IngestResponse(
        guidelineChunks=guideline_chunks,
        postChunks=post_chunks,
    )


@router.delete("/brand-data/{brandId}", response_model=DeleteBrandDataResponse)
def delete_brand_data(
    brandId: str,
    post_id: str | None = Query(default=None, alias="postId"),
    campaign_id: str | None = Query(default=None, alias="campaignId"),
    _: None = Depends(verify_internal_key),
) -> DeleteBrandDataResponse:
    """Delete brand vectors, optionally scoped to a single postId or campaignId."""
    cleaned_brand_id = brandId.strip()
    if not cleaned_brand_id:
        raise HTTPException(status_code=422, detail="brandId must not be empty.")

    try:
        query = DeleteBrandDataQuery(postId=post_id, campaignId=campaign_id)
    except ValidationError:
        raise HTTPException(
            status_code=422,
            detail="Provide either postId or campaignId, never both.",
        )

    try:
        delete_brand_vectors(
            brand_id=cleaned_brand_id,
            post_id=query.post_id,
            campaign_id=query.campaign_id,
        )
    except Exception as exc:
        logger.error("Brand data deletion failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=502,
            detail="Failed to delete brand data from vector store.",
        )

    return DeleteBrandDataResponse(deleted=True)


@router.post("/index-approved-post", response_model=IndexApprovedPostResponse)
def index_approved_post(
    payload: IndexApprovedPostRequest,
    _: None = Depends(verify_internal_key),
) -> IndexApprovedPostResponse:
    """Index or replace a single approved post vector in Qdrant."""
    try:
        index_approved_post_vector(
            brand_id=payload.brand_id,
            campaign_id=payload.campaign_id,
            post_id=payload.post_id,
            platform=payload.platform,
            content=payload.content,
        )
    except Exception as exc:
        logger.error("Approved post indexing failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=502,
            detail="Failed to index approved post in vector store.",
        )

    return IndexApprovedPostResponse(indexed=True)
