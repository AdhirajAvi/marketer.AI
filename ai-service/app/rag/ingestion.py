from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from qdrant_client import QdrantClient, models

from app.core.config import (
    get_chunk_overlap,
    get_chunk_size,
    get_qdrant_collection,
)
from app.rag.embeddings import DOCUMENT_TASK_TYPE, get_embeddings
from app.rag.vector_store import (
    build_brand_filter,
    ensure_collection,
    get_qdrant_client,
)
from app.schemas.rag import PreviousPostInput

DOC_TYPE_GUIDELINE = "brand_guideline"
DOC_TYPE_PREVIOUS_POST = "previous_post"
DOC_TYPE_APPROVED_POST = "approved_post"


def build_brand_documents(
    brand_id: str,
    guidelines: str | None = None,
    previous_posts: list[PreviousPostInput] | None = None,
    *,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> tuple[list[Document], int, int]:
    """Chunk brand guidelines and previous posts into LangChain Documents."""
    size = chunk_size if chunk_size is not None else get_chunk_size()
    overlap = chunk_overlap if chunk_overlap is not None else get_chunk_overlap()
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=size,
        chunk_overlap=overlap,
    )

    documents: list[Document] = []
    guideline_count = 0
    post_count = 0

    if guidelines and guidelines.strip():
        chunks = splitter.split_text(guidelines.strip())
        for idx, chunk in enumerate(chunks):
            if not chunk.strip():
                continue
            documents.append(
                Document(
                    page_content=chunk,
                    metadata={
                        "brandId": brand_id,
                        "documentType": DOC_TYPE_GUIDELINE,
                        "platform": None,
                        "chunkIndex": idx,
                    },
                )
            )
            guideline_count += 1

    for post in previous_posts or []:
        text = post.content.strip() if post.content else ""
        if not text:
            continue
        # Keep each previous post as a single chunk unless it exceeds CHUNK_SIZE.
        chunks = splitter.split_text(text) if len(text) > size else [text]
        for idx, chunk in enumerate(chunks):
            if not chunk.strip():
                continue
            documents.append(
                Document(
                    page_content=chunk,
                    metadata={
                        "brandId": brand_id,
                        "documentType": DOC_TYPE_PREVIOUS_POST,
                        "platform": post.platform,
                        "chunkIndex": idx,
                    },
                )
            )
            post_count += 1

    return documents, guideline_count, post_count


def ingest_brand_data(
    brand_id: str,
    guidelines: str | None = None,
    previous_posts: list[PreviousPostInput] | None = None,
    *,
    client: QdrantClient | None = None,
    embeddings: Embeddings | None = None,
    collection_name: str | None = None,
) -> tuple[int, int]:
    """Idempotently replace brand_guideline and previous_post chunks for a brand.

    Never deletes approved_post points.
    """
    qdrant_client = client if client is not None else get_qdrant_client()
    name = collection_name or get_qdrant_collection()

    documents, guideline_count, post_count = build_brand_documents(
        brand_id=brand_id,
        guidelines=guidelines,
        previous_posts=previous_posts,
    )

    if not documents:
        # Still remove stale guideline/previous_post chunks if the collection exists.
        if qdrant_client.collection_exists(name):
            stale_filter = build_brand_filter(
                brand_id,
                document_types=[DOC_TYPE_GUIDELINE, DOC_TYPE_PREVIOUS_POST],
            )
            qdrant_client.delete(
                collection_name=name,
                points_selector=models.FilterSelector(filter=stale_filter),
                wait=True,
            )
        return 0, 0

    embed_model = (
        embeddings if embeddings is not None else get_embeddings(task_type=DOCUMENT_TASK_TYPE)
    )
    vector_store = ensure_collection(
        client=qdrant_client,
        embeddings=embed_model,
        collection_name=name,
    )

    stale_filter = build_brand_filter(
        brand_id,
        document_types=[DOC_TYPE_GUIDELINE, DOC_TYPE_PREVIOUS_POST],
    )
    qdrant_client.delete(
        collection_name=name,
        points_selector=models.FilterSelector(filter=stale_filter),
        wait=True,
    )

    vector_store.add_documents(documents)
    return guideline_count, post_count


def delete_brand_data(
    brand_id: str,
    *,
    post_id: str | None = None,
    campaign_id: str | None = None,
    client: QdrantClient | None = None,
    collection_name: str | None = None,
) -> None:
    """Delete Qdrant points for a brand, optionally narrowed to one post or campaign."""
    if post_id and campaign_id:
        raise ValueError("Provide either postId or campaignId, never both.")

    if post_id:
        delete_filter = build_brand_filter(
            brand_id,
            document_types=[DOC_TYPE_APPROVED_POST],
            post_id=post_id,
        )
    elif campaign_id:
        delete_filter = build_brand_filter(
            brand_id,
            document_types=[DOC_TYPE_APPROVED_POST],
            campaign_id=campaign_id,
        )
    else:
        delete_filter = build_brand_filter(brand_id)

    qdrant_client = client if client is not None else get_qdrant_client()
    name = collection_name or get_qdrant_collection()

    if not qdrant_client.collection_exists(name):
        return

    qdrant_client.delete(
        collection_name=name,
        points_selector=models.FilterSelector(filter=delete_filter),
        wait=True,
    )
