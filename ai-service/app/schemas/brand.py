from pydantic import BaseModel, ConfigDict, Field


class BrandProfile(BaseModel):
    """Represents a brand's identity, voice, and communication constraints."""

    model_config = ConfigDict(populate_by_name=True)

    brand_name: str = Field(..., alias="brandName", min_length=1)
    description: str = Field(..., min_length=1)
    industry: str = Field(..., min_length=1)
    target_audience: str = Field(..., alias="targetAudience", min_length=1)
    tone: list[str] = Field(..., min_length=1)
    writing_style: str = Field(..., alias="writingStyle", min_length=1)
    preferred_cta: list[str] = Field(..., alias="preferredCTA", min_length=1)
    avoid_words: list[str] = Field(default_factory=list, alias="avoidWords")
    guidelines: str | None = Field(default=None)
