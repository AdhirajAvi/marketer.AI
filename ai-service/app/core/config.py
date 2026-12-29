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
    return os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")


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


def _get_positive_int_env(name: str, default: int, *, allow_zero: bool = False) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw.strip())
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer.") from exc
    minimum = 0 if allow_zero else 1
    if value < minimum:
        raise ValueError(f"{name} must be >= {minimum}.")
    return value


def get_qdrant_url() -> str:
    """Return the Qdrant server URL."""
    return os.getenv("QDRANT_URL", "http://localhost:6333").strip() or "http://localhost:6333"


def get_qdrant_api_key() -> str | None:
    """Return the optional Qdrant API key, or None when running locally without auth."""
    key = os.getenv("QDRANT_API_KEY", "").strip()
    return key or None


def get_qdrant_collection() -> str:
    """Return the Qdrant collection name for brand voice chunks."""
    return os.getenv("QDRANT_COLLECTION", "brand_voice").strip() or "brand_voice"


def get_embedding_model() -> str:
    """Return the configured Gemini embedding model name."""
    return (
        os.getenv("EMBEDDING_MODEL", "gemini-embedding-2-preview").strip()
        or "gemini-embedding-2-preview"
    )


def get_chunk_size() -> int:
    """Return the text splitter chunk size (characters)."""
    return _get_positive_int_env("CHUNK_SIZE", 1000)


def get_chunk_overlap() -> int:
    """Return the text splitter overlap (characters), validated against chunk size."""
    overlap = _get_positive_int_env("CHUNK_OVERLAP", 200, allow_zero=True)
    chunk_size = get_chunk_size()
    if overlap >= chunk_size:
        raise ValueError("CHUNK_OVERLAP must be smaller than CHUNK_SIZE.")
    return overlap


def get_rag_top_k_posts() -> int:
    """Return the max number of example posts retrieved per platform."""
    return _get_positive_int_env("RAG_TOP_K_POSTS", 3)


def get_rag_top_k_guidelines() -> int:
    """Return the max number of brand guideline chunks retrieved."""
    return _get_positive_int_env("RAG_TOP_K_GUIDELINES", 3)
