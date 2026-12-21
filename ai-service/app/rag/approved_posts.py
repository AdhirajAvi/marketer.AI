from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from qdrant_client import QdrantClient, models

from app.core.config import get_qdrant_collection
from app.rag.embeddings import DOCUMENT_TASK_TYPE, get_embeddings
from app.rag.ingestion import DOC_TYPE_APPROVED_POST
from app.rag.vector_store import (
    build_brand_filter,
    ensure_collection,
    get_qdrant_client,
)


def index_approved_post(
    brand_id: str,
    campaign_id: str,
    post_id: str,
    platform: str,
    content: str,
    *,
    client: QdrantClient | None = None,
    embeddings: Embeddings | None = None,
    collection_name: str | None = None,
) -> None:
    """Replace any existing vector for this approved post with one fresh chunk."""
    text = content.strip()
    if not text:
        raise ValueError("Approved post content must not be empty.")

    qdrant_client = client if client is not None else get_qdrant_client()
    embed_model = (
        embeddings if embeddings is not None else get_embeddings(task_type=DOCUMENT_TASK_TYPE)
    )
    name = collection_name or get_qdrant_collection()

    vector_store = ensure_collection(
        client=qdrant_client,
        embeddings=embed_model,
        collection_name=name,
    )

    existing_filter = build_brand_filter(
        brand_id,
        document_types=[DOC_TYPE_APPROVED_POST],
        post_id=post_id,
    )
    qdrant_client.delete(
        collection_name=name,
        points_selector=models.FilterSelector(filter=existing_filter),
        wait=True,
    )

    doc = Document(
        page_content=text,
        metadata={
            "brandId": brand_id,
            "documentType": DOC_TYPE_APPROVED_POST,
            "platform": platform,
            "campaignId": campaign_id,
            "postId": post_id,
        },
    )
    vector_store.add_documents([doc])
