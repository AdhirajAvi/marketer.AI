"""Stop 6: Targeted offline tests filling gaps in existing Phase 1-4 suites.

Covers:
- Empty blog content ("") rejected with 422
- Persistent LLM failure on /generate-content returns 502 without leaking internals
- Invalid LLM output on /regenerate-post returns 502 without retry
- Persistent LLM failure on /regenerate-post returns 502 without leaking internals
"""

import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import app
from app.schemas.post import SocialPost
from app.schemas.rag import BrandContext


def _sample_payload() -> dict:
    return {
        "brandId": "eval-stop6-brand",
        "brand": {
            "brandName": "Eval Clinic",
            "description": "Synthetic clinic software for testing.",
            "industry": "Healthcare Technology",
            "targetAudience": "Clinic operations leads",
            "tone": ["Clear", "Calm"],
            "writingStyle": "Short direct sentences",
            "preferredCTA": ["Read the brief"],
            "avoidWords": ["miracle"],
            "guidelines": "Stay evidence-grounded.",
        },
        "blog": {
            "title": "Synthetic Blog Title",
            "content": "Synthetic blog body with clear process advice.",
        },
    }


def _sample_regen_payload() -> dict:
    return {
        **_sample_payload(),
        "platform": "X",
        "currentPost": {
            "platform": "X",
            "content": "Old post content.",
            "hashtags": ["Ops"],
            "cta": "Read the brief",
        },
        "instruction": "Keep it concise",
    }


class TestStop6Gaps(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_generate_content_empty_blog_string_returns_422(self) -> None:
        payload = _sample_payload()
        payload["blog"]["content"] = ""
        with patch.dict(os.environ, {"AI_SERVICE_KEY": "test-secret"}):
            res = self.client.post(
                "/generate-content",
                json=payload,
                headers={"X-Internal-Key": "test-secret"},
            )
        self.assertEqual(res.status_code, 422)

    @patch("app.api.routes.retrieve_brand_context", return_value=BrandContext())
    @patch("app.api.routes.generate_social_posts")
    def test_generate_content_persistent_llm_failure_returns_502(
        self, mock_gen, _mock_rag
    ) -> None:
        mock_gen.side_effect = ConnectionError("secret upstream trace")
        with patch.dict(os.environ, {"AI_SERVICE_KEY": "test-secret"}):
            res = self.client.post(
                "/generate-content",
                json=_sample_payload(),
                headers={"X-Internal-Key": "test-secret"},
            )
        self.assertEqual(res.status_code, 502)
        self.assertEqual(mock_gen.call_count, 2)
        self.assertNotIn("secret upstream trace", res.json().get("detail", ""))

    @patch("app.api.routes.retrieve_brand_context", return_value=BrandContext())
    @patch("app.api.routes.generate_social_posts")
    def test_generate_content_runtime_error_returns_502_without_retry(
        self, mock_gen, _mock_rag
    ) -> None:
        mock_gen.side_effect = RuntimeError("internal crash")
        with patch.dict(os.environ, {"AI_SERVICE_KEY": "test-secret"}):
            res = self.client.post(
                "/generate-content",
                json=_sample_payload(),
                headers={"X-Internal-Key": "test-secret"},
            )
        self.assertEqual(res.status_code, 502)
        self.assertEqual(mock_gen.call_count, 1)
        self.assertNotIn("internal crash", res.json().get("detail", ""))

    @patch("app.api.routes.retrieve_brand_context", return_value=BrandContext())
    @patch("app.api.routes.regenerate_social_post")
    def test_regenerate_post_invalid_llm_output_returns_502_without_retry(
        self, mock_regen, _mock_rag
    ) -> None:
        try:
            SocialPost(platform="InvalidPlatform", content="", hashtags=[], cta="")
        except ValidationError as err:
            mock_regen.side_effect = err

        with patch.dict(os.environ, {"AI_SERVICE_KEY": "test-secret"}):
            res = self.client.post(
                "/regenerate-post",
                json=_sample_regen_payload(),
                headers={"X-Internal-Key": "test-secret"},
            )
        self.assertEqual(res.status_code, 502)
        self.assertEqual(mock_regen.call_count, 1)

    @patch("app.api.routes.retrieve_brand_context", return_value=BrandContext())
    @patch("app.api.routes.regenerate_social_post")
    def test_regenerate_post_persistent_llm_failure_returns_502(
        self, mock_regen, _mock_rag
    ) -> None:
        mock_regen.side_effect = ConnectionError("provider exploded")
        with patch.dict(os.environ, {"AI_SERVICE_KEY": "test-secret"}):
            res = self.client.post(
                "/regenerate-post",
                json=_sample_regen_payload(),
                headers={"X-Internal-Key": "test-secret"},
            )
        self.assertEqual(res.status_code, 502)
        self.assertEqual(mock_regen.call_count, 2)
        self.assertNotIn("provider exploded", res.json().get("detail", ""))
