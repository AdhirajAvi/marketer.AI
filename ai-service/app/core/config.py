import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai

# Load environment variables from ai-service/.env
ENV_PATH = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=ENV_PATH, override=True)


def get_gemini_api_key() -> str:
    """Return the Gemini API key from environment variables."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key or api_key == "your_gemini_api_key_here":
        raise ValueError(
            "GEMINI_API_KEY is missing or unset. "
            "Copy .env.example to .env and set your valid GEMINI_API_KEY."
        )
    return api_key


def get_gemini_model() -> str:
    """Return the configured Gemini model name."""
    return os.getenv("GEMINI_MODEL", "gemini-3.8-flash")


def get_genai_client() -> genai.Client:
    """Create and return a configured Google GenAI client."""
    return genai.Client(api_key=get_gemini_api_key())


def get_internal_api_key() -> str:
    """Return the shared internal API key for backend-to-AI-service auth."""
    key = os.getenv("AI_SERVICE_KEY")
    if not key or key == "replace_with_shared_internal_secret":
        raise ValueError(
            "AI_SERVICE_KEY is missing or unset. "
            "Set AI_SERVICE_KEY in ai-service/.env to match the Node backend."
        )
    return key
