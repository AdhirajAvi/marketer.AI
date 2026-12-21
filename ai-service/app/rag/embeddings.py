from langchain_google_genai import GoogleGenerativeAIEmbeddings

from app.core.config import get_embedding_model, get_gemini_api_key

# Task types passed to Gemini embeddings so stored chunks and search queries
# use the matching embedding mode.
DOCUMENT_TASK_TYPE = "retrieval_document"
QUERY_TASK_TYPE = "retrieval_query"


def get_embeddings(task_type: str | None = None) -> GoogleGenerativeAIEmbeddings:
    """Return a configured GoogleGenerativeAIEmbeddings instance from env config."""
    return GoogleGenerativeAIEmbeddings(
        model=get_embedding_model(),
        google_api_key=get_gemini_api_key(),
        task_type=task_type,
    )
