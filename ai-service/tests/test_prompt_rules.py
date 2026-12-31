from app.prompts.generator_prompts import (
    PLATFORM_STYLE_SPECS,
    REGENERATE_SYSTEM_PROMPT,
    SYSTEM_PROMPT,
    build_generation_prompt,
    build_regeneration_prompt,
)
from app.schemas.blog import BlogInput
from app.schemas.brand import BrandProfile
from app.schemas.post import SocialPost
from app.schemas.rag import BrandContext


def _sample_brand() -> BrandProfile:
    return BrandProfile(
        brandName="TestBrand",
        description="Simple test software for teams.",
        industry="Software",
        targetAudience="Engineers",
        tone=["Clear", "Calm"],
        writingStyle="Short sentences.",
        preferredCTA=["Read the guide"],
        avoidWords=["magic"],
        guidelines="Keep posts concise.",
    )


def _sample_blog() -> BlogInput:
    return BlogInput(
        title="Cleaner Handoffs",
        content="Clear handoffs save teams time and reduce confusion across projects.",
    )


def _sample_context() -> BrandContext:
    return BrandContext(
        guideline_chunks=["Stay factual and concise."],
        example_posts={
            "LinkedIn": ["Example post line. Request a walkthrough when your team is ready."],
            "X": ["Example X line. Read the guide."],
        },
    )


def test_system_prompts_require_cta_only_in_cta_field() -> None:
    for prompt in (SYSTEM_PROMPT, REGENERATE_SYSTEM_PROMPT):
        lower = prompt.lower()
        assert "only in the `cta` field" in lower
        assert "do not repeat" in lower


def test_system_prompts_and_x_spec_keep_280_combined_limit() -> None:
    for prompt in (SYSTEM_PROMPT, REGENERATE_SYSTEM_PROMPT):
        assert "280" in prompt
        assert "content + hashtags + cta" in prompt.lower()
    x_spec = PLATFORM_STYLE_SPECS["X"].lower()
    assert "280" in x_spec
    assert "content" in x_spec and "hashtags" in x_spec and "cta" in x_spec


def test_platform_specs_do_not_tell_model_to_put_cta_inside_content() -> None:
    assert "cta on the last line" not in PLATFORM_STYLE_SPECS["LinkedIn"].lower()
    assert "cta near the end" not in PLATFORM_STYLE_SPECS["Facebook"].lower()


def test_retrieved_context_forbids_reusing_example_sentences_and_closings() -> None:
    gen_prompt = build_generation_prompt(_sample_brand(), _sample_blog(), _sample_context())
    regen_prompt = build_regeneration_prompt(
        _sample_brand(),
        _sample_blog(),
        "LinkedIn",
        SocialPost(
            platform="LinkedIn",
            content="Current body text.",
            hashtags=["ops"],
            cta="Read the guide",
        ),
        brand_context=_sample_context(),
    )
    for prompt in (gen_prompt, regen_prompt):
        lower = prompt.lower()
        assert "apart from the brand's preferred cta wording" in lower
        assert "never reuse a sentence or closing line from the examples" in lower
