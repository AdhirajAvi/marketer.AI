from collections import Counter
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.blog import BlogSummary

Platform = Literal["LinkedIn", "Instagram", "X", "Facebook"]

REQUIRED_PLATFORM_COUNTS: dict[Platform, int] = {
    "LinkedIn": 3,
    "Instagram": 2,
    "X": 3,
    "Facebook": 2,
}


class SocialPost(BaseModel):
    """A single platform-specific social media post."""

    platform: Platform
    content: str = Field(..., min_length=1)
    hashtags: list[str] = Field(default_factory=list)
    cta: str = Field(..., min_length=1)


class GeneratedPostsResponse(BaseModel):
    """Complete Phase 1 output: extracted blog summary + 10 validated posts."""

    model_config = ConfigDict(populate_by_name=True)

    blog_summary: BlogSummary = Field(..., alias="blogSummary")
    posts: list[SocialPost]


    # checker!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
    @model_validator(mode="after")
    def validate_post_distribution(self) -> "GeneratedPostsResponse":
        expected_total = sum(REQUIRED_PLATFORM_COUNTS.values())
        if len(self.posts) != expected_total:
            raise ValueError(
                f"Expected {expected_total} posts, got {len(self.posts)}."
            )

        counts = Counter(post.platform for post in self.posts)
        mismatches = [
            f"{platform}: expected {expected}, got {counts.get(platform, 0)}"
            for platform, expected in REQUIRED_PLATFORM_COUNTS.items()
            if counts.get(platform, 0) != expected
        ]
        if mismatches:
            raise ValueError(
                "Invalid platform distribution: " + "; ".join(mismatches)
            )
        return self
    # !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
