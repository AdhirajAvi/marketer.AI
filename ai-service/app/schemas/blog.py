from pydantic import BaseModel, ConfigDict, Field, field_validator


class BlogInput(BaseModel):
    """Input blog payload submitted by the user."""

    title: str = Field(..., min_length=1)
    content: str = Field(..., min_length=1)


    # checker!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
    @field_validator("title", "content")
    @classmethod
    def must_not_be_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field must not be empty or whitespace only.")
        return stripped
    # !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!

class BlogSummary(BaseModel):
    """Structured key information extracted from the source blog."""

    model_config = ConfigDict(populate_by_name=True)

    topic: str = Field(..., min_length=1)
    main_message: str = Field(..., alias="mainMessage", min_length=1)
    key_points: list[str] = Field(..., alias="keyPoints", min_length=1)
    target_audience: str = Field(..., alias="targetAudience", min_length=1)
    key_takeaways: list[str] = Field(..., alias="keyTakeaways", min_length=1)
