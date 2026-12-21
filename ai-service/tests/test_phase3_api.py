import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import app
from app.schemas.blog import BlogSummary
from app.schemas.post import GeneratedPostsResponse, SocialPost
from app.schemas.rag import BrandContext


def _sample_payload() -> dict:
    return {
        "brandId": "brand-test-1",
        "brand": {
            "brandName": "MediCare AI",
            "description": "An AI-powered healthcare technology company.",
            "industry": "Healthcare Technology",
            "targetAudience": "Healthcare professionals and patients",
            "tone": ["Professional", "Trustworthy", "Informative"],
            "writingStyle": "Simple English with short sentences",
            "preferredCTA": ["Learn More", "Book a Demo"],
            "avoidWords": ["Miracle"],
            "guidelines": "Keep medical communication clear and evidence-grounded.",
        },
        "blog": {
            "title": "10 Ways AI Is Transforming Healthcare",
            "content": "Artificial intelligence assists clinicians with diagnostics and monitoring.",
        },
    }


def _sample_result() -> GeneratedPostsResponse:
    summary = BlogSummary(
        topic="AI in Healthcare",
        mainMessage="AI improves healthcare efficiency.",
        keyPoints=["Diagnostics", "Monitoring"],
        targetAudience="Healthcare professionals",
        keyTakeaways=["AI acts as a reliable assistant."],
    )
    posts = []
    for platform, count in [("LinkedIn", 3), ("Instagram", 2), ("X", 3), ("Facebook", 2)]:
        for i in range(count):
            posts.append(
                SocialPost(
                    platform=platform,
                    content=f"Sample {platform} post #{i + 1} (Miracle free)" if i > 0 else f"Sample {platform} Miracle post",
                    hashtags=["Healthcare", "AI"],
                    cta="Learn More",
                )
            )
    return GeneratedPostsResponse(blogSummary=summary, posts=posts)


class TestPhase3FastAPI(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_health_is_public_and_returns_model(self) -> None:
        res = self.client.get("/health")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["status"], "ok")
        self.assertIn("model", body)

    def test_generate_content_requires_valid_internal_key(self) -> None:
        with patch.dict(os.environ, {"AI_SERVICE_KEY": "test-secret"}):
            res_missing = self.client.post("/generate-content", json=_sample_payload())
            self.assertEqual(res_missing.status_code, 401)

            res_wrong = self.client.post(
                "/generate-content",
                json=_sample_payload(),
                headers={"X-Internal-Key": "wrong-secret"},
            )
            self.assertEqual(res_wrong.status_code, 401)

    def test_generate_content_invalid_payload_returns_422(self) -> None:
        bad_payload = _sample_payload()
        bad_payload["blog"]["content"] = "   "
        with patch.dict(os.environ, {"AI_SERVICE_KEY": "test-secret"}):
            res = self.client.post(
                "/generate-content",
                json=bad_payload,
                headers={"X-Internal-Key": "test-secret"},
            )
        self.assertEqual(res.status_code, 422)

    @patch("app.api.routes.retrieve_brand_context", return_value=BrandContext())
    @patch("app.api.routes.generate_social_posts")
    def test_generate_content_success_with_violations(self, mock_gen, _mock_rag) -> None:
        mock_gen.return_value = _sample_result()
        with patch.dict(os.environ, {"AI_SERVICE_KEY": "test-secret"}):
            res = self.client.post(
                "/generate-content",
                json=_sample_payload(),
                headers={"X-Internal-Key": "test-secret"},
            )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(len(data["posts"]), 10)
        self.assertIn("blogSummary", data)
        self.assertIn("avoidWordViolations", data)
        self.assertTrue(len(data["avoidWordViolations"]) >= 1)

    @patch("app.api.routes.retrieve_brand_context", return_value=BrandContext())
    @patch("app.api.routes.generate_social_posts")
    def test_generate_content_retries_once_on_transient_error(self, mock_gen, _mock_rag) -> None:
        mock_gen.side_effect = [ConnectionError("transient"), _sample_result()]
        with patch.dict(os.environ, {"AI_SERVICE_KEY": "test-secret"}):
            res = self.client.post(
                "/generate-content",
                json=_sample_payload(),
                headers={"X-Internal-Key": "test-secret"},
            )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(mock_gen.call_count, 2)

    @patch("app.api.routes.retrieve_brand_context", return_value=BrandContext())
    @patch("app.api.routes.generate_social_posts")
    def test_generate_content_timeout_returns_504(self, mock_gen, _mock_rag) -> None:
        mock_gen.side_effect = TimeoutError("timed out")
        with patch.dict(os.environ, {"AI_SERVICE_KEY": "test-secret"}):
            res = self.client.post(
                "/generate-content",
                json=_sample_payload(),
                headers={"X-Internal-Key": "test-secret"},
            )
        self.assertEqual(res.status_code, 504)
        self.assertEqual(mock_gen.call_count, 2)

    @patch("app.api.routes.retrieve_brand_context", return_value=BrandContext())
    @patch("app.api.routes.generate_social_posts")
    def test_generate_content_invalid_llm_output_returns_502_without_retry(self, mock_gen, _mock_rag) -> None:
        try:
            BlogSummary(topic="", mainMessage="", keyPoints=[], targetAudience="", keyTakeaways=[])
        except ValidationError as err:
            mock_gen.side_effect = err

        with patch.dict(os.environ, {"AI_SERVICE_KEY": "test-secret"}):
            res = self.client.post(
                "/generate-content",
                json=_sample_payload(),
                headers={"X-Internal-Key": "test-secret"},
            )
        self.assertEqual(res.status_code, 502)
        self.assertEqual(mock_gen.call_count, 1)

    @patch("app.api.routes.retrieve_brand_context", return_value=BrandContext())
    @patch("app.api.routes.regenerate_social_post")
    def test_regenerate_post_success(self, mock_regen, _mock_rag) -> None:
        mock_regen.return_value = SocialPost(
            platform="X",
            content="Fresh AI healthcare angle under 280 chars.",
            hashtags=["HealthAI"],
            cta="Learn More",
        )
        payload = {
            **_sample_payload(),
            "platform": "X",
            "currentPost": {
                "platform": "X",
                "content": "Old X post.",
                "hashtags": ["AI"],
                "cta": "Learn More",
            },
            "instruction": "Make it punchier",
        }
        with patch.dict(os.environ, {"AI_SERVICE_KEY": "test-secret"}):
            res = self.client.post(
                "/regenerate-post",
                json=payload,
                headers={"X-Internal-Key": "test-secret"},
            )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["post"]["platform"], "X")
        self.assertEqual(body["avoidWordViolations"], [])

    def test_regenerate_post_platform_mismatch_returns_422(self) -> None:
        payload = {
            **_sample_payload(),
            "platform": "LinkedIn",
            "currentPost": {
                "platform": "X",
                "content": "Old X post.",
                "hashtags": ["AI"],
                "cta": "Learn More",
            },
        }
        with patch.dict(os.environ, {"AI_SERVICE_KEY": "test-secret"}):
            res = self.client.post(
                "/regenerate-post",
                json=payload,
                headers={"X-Internal-Key": "test-secret"},
            )
        self.assertEqual(res.status_code, 422)
