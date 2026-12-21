from langchain_core.embeddings import Embeddings
from langchain_qdrant import QdrantVectorStore
from qdrant_client import QdrantClient

from app.core.config import (
    get_qdrant_collection,
    get_rag_top_k_guidelines,
    get_rag_top_k_posts,
)
from app.rag.embeddings import QUERY_TASK_TYPE, get_embeddings
from app.rag.ingestion import (
    DOC_TYPE_APPROVED_POST,
    DOC_TYPE_GUIDELINE,
    DOC_TYPE_PREVIOUS_POST,
)
from app.rag.vector_store import (
    METADATA_PAYLOAD_KEY,
    build_brand_filter,
    get_qdrant_client,
)
from app.schemas.post import Platform
from app.schemas.rag import BrandContext

QUERY_BLOG_EXCERPT_CHARS = 1500


def _build_query_text(blog_title: str, blog_text: str) -> str:
    """Combine blog title with the first ~1500 characters of the blog body."""
    title = blog_title.strip() if blog_title else ""
    excerpt = blog_text.strip()[:QUERY_BLOG_EXCERPT_CHARS] if blog_text else ""
    if title and excerpt:
        return f"{title}\n\n{excerpt}"
    return title or excerpt


def retrieve_brand_context(
    brand_id: str,
    blog_title: str,
    blog_text: str,
    platforms: list[Platform],
    *,
    client: QdrantClient | None = None,
    embeddings: Embeddings | None = None,
    collection_name: str | None = None,
    top_k_guidelines: int | None = None,
    top_k_posts: int | None = None,
) -> BrandContext:
    """Retrieve brand guidelines and per-platform example posts from Qdrant.

    Every query is strictly filtered by brand_id via build_brand_filter().
    Returns an empty BrandContext when the collection or brand has no data.
    """
    # Validate brand_id up front even if the collection does not exist yet.
    guideline_filter = build_brand_filter(
        brand_id,
        document_types=[DOC_TYPE_GUIDELINE],
    )

    qdrant_client = client if client is not None else get_qdrant_client()
    name = collection_name or get_qdrant_collection()

    if not qdrant_client.collection_exists(name):
        return BrandContext()

    query = _build_query_text(blog_title, blog_text)
    if not query:
        return BrandContext()

    embed_model = (
        embeddings if embeddings is not None else get_embeddings(task_type=QUERY_TASK_TYPE)
    )
    k_guidelines = (
        top_k_guidelines if top_k_guidelines is not None else get_rag_top_k_guidelines()
    )
    k_posts = top_k_posts if top_k_posts is not None else get_rag_top_k_posts()

    vector_store = QdrantVectorStore(
        client=qdrant_client,
        collection_name=name,
        embedding=embed_model,
        metadata_payload_key=METADATA_PAYLOAD_KEY,
    )

    guideline_docs = vector_store.similarity_search(
        query=query,
        k=k_guidelines,
        filter=guideline_filter,
    )
    guideline_chunks = [doc.page_content for doc in guideline_docs if doc.page_content.strip()]

    example_posts: dict[Platform, list[str]] = {}
    for platform in platforms:
        post_filter = build_brand_filter(
            brand_id,
            document_types=[DOC_TYPE_PREVIOUS_POST, DOC_TYPE_APPROVED_POST],
            platform=platform,
        )
        docs = vector_store.similarity_search(
            query=query,
            k=k_posts,
            filter=post_filter,
        )
        texts = [doc.page_content for doc in docs if doc.page_content.strip()]
        if texts:
            example_posts[platform] = texts

    return BrandContext(
        guideline_chunks=guideline_chunks,
        example_posts=example_posts,
    )
