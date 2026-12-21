from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.post import Platform


class PreviousPostInput(BaseModel):
    """A sample post previously pasted by the user into a brand profile."""

    platform: Platform
    content: str


class IngestRequest(BaseModel):
    """Request body for POST /ingest-brand-data."""

    model_config = ConfigDict(populate_by_name=True)

    brand_id: str = Field(..., alias="brandId", min_length=1)
    guidelines: str | None = None
    previous_posts: list[PreviousPostInput] = Field(
        default_factory=list, alias="previousPosts"
    )

    @field_validator("brand_id")
    @classmethod
    def brand_id_must_not_be_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("brandId must not be empty or whitespace.")
        return cleaned


class IngestResponse(BaseModel):
    """Response body reporting how many chunks were indexed."""

    model_config = ConfigDict(populate_by_name=True)

    guideline_chunks: int = Field(..., alias="guidelineChunks")
    post_chunks: int = Field(..., alias="postChunks")


class DeleteBrandDataQuery(BaseModel):
    """Optional query parameters for DELETE /brand-data/{brandId}."""

    model_config = ConfigDict(populate_by_name=True)

    post_id: str | None = Field(default=None, alias="postId")
    campaign_id: str | None = Field(default=None, alias="campaignId")

    @field_validator("post_id", "campaign_id")
    @classmethod
    def strip_optional_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @model_validator(mode="after")
    def reject_both_ids(self) -> "DeleteBrandDataQuery":
        if self.post_id and self.campaign_id:
            raise ValueError("Provide either postId or campaignId, never both.")
        return self


class DeleteBrandDataResponse(BaseModel):
    """Response body confirming a scoped brand-data deletion."""

    deleted: bool = True


class IndexApprovedPostRequest(BaseModel):
    """Request body for POST /index-approved-post."""

    model_config = ConfigDict(populate_by_name=True)

    brand_id: str = Field(..., alias="brandId", min_length=1)
    campaign_id: str = Field(..., alias="campaignId", min_length=1)
    post_id: str = Field(..., alias="postId", min_length=1)
    platform: Platform
    content: str = Field(..., min_length=1)

    @field_validator("brand_id", "campaign_id", "post_id", "content")
    @classmethod
    def must_not_be_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be empty or whitespace.")
        return cleaned


class IndexApprovedPostResponse(BaseModel):
    """Response body confirming an approved post was indexed."""

    indexed: bool = True


class BrandContext(BaseModel):
    """Retrieved brand-voice context used to ground generation prompts."""

    guideline_chunks: list[str] = Field(default_factory=list)
    example_posts: dict[Platform, list[str]] = Field(default_factory=dict)

    def has_context(self) -> bool:
        """Return True if at least one guideline chunk or example post was retrieved."""
        if self.guideline_chunks:
            return True
        return any(bool(posts) for posts in self.example_posts.values())
