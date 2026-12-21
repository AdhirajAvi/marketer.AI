import logging

from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_qdrant import QdrantVectorStore
from qdrant_client import QdrantClient, models

from app.core.config import (
    get_qdrant_api_key,
    get_qdrant_collection,
    get_qdrant_url,
)
from app.rag.embeddings import QUERY_TASK_TYPE, get_embeddings

logger = logging.getLogger(__name__)

# QdrantVectorStore stores Document.metadata under this top-level payload key by default,
# so payload indexes and filters must reference "metadata.<field>".
METADATA_PAYLOAD_KEY = "metadata"
PAYLOAD_INDEX_FIELDS = (
    "brandId",
    "documentType",
    "platform",
    "campaignId",
    "postId",
)


def build_brand_filter(
    brand_id: str,
    *,
    document_types: list[str] | None = None,
    platform: str | None = None,
    campaign_id: str | None = None,
    post_id: str | None = None,
) -> models.Filter:
    """Build a Qdrant filter that ALWAYS scopes by brandId (no unfiltered path)."""
    cleaned_brand_id = brand_id.strip() if isinstance(brand_id, str) else ""
    if not cleaned_brand_id:
        raise ValueError("brand_id is required for every Qdrant filter.")

    must_conditions: list[models.Condition] = [
        models.FieldCondition(
            key=f"{METADATA_PAYLOAD_KEY}.brandId",
            match=models.MatchValue(value=cleaned_brand_id),
        )
    ]

    if document_types:
        if len(document_types) == 1:
            must_conditions.append(
                models.FieldCondition(
                    key=f"{METADATA_PAYLOAD_KEY}.documentType",
                    match=models.MatchValue(value=document_types[0]),
                )
            )
        else:
            must_conditions.append(
                models.FieldCondition(
                    key=f"{METADATA_PAYLOAD_KEY}.documentType",
                    match=models.MatchAny(any=document_types),
                )
            )

    if platform:
        must_conditions.append(
            models.FieldCondition(
                key=f"{METADATA_PAYLOAD_KEY}.platform",
                match=models.MatchValue(value=platform),
            )
        )

    if campaign_id:
        must_conditions.append(
            models.FieldCondition(
                key=f"{METADATA_PAYLOAD_KEY}.campaignId",
                match=models.MatchValue(value=campaign_id),
            )
        )

    if post_id:
        must_conditions.append(
            models.FieldCondition(
                key=f"{METADATA_PAYLOAD_KEY}.postId",
                match=models.MatchValue(value=post_id),
            )
        )

    return models.Filter(must=must_conditions)


def get_qdrant_client(timeout: int | None = None) -> QdrantClient:
    """Create a QdrantClient pointing at the configured URL and optional API key."""
    kwargs = {
        "url": get_qdrant_url(),
        "api_key": get_qdrant_api_key(),
    }
    if timeout is not None:
        kwargs["timeout"] = timeout
    return QdrantClient(**kwargs)


def is_qdrant_reachable(timeout: int = 2) -> bool:
    """Quickly check whether Qdrant responds without raising or calling embeddings."""
    try:
        client = get_qdrant_client(timeout=timeout)
        client.get_collections()
        return True
    except Exception as exc:
        logger.warning("Qdrant health check failed: %s", type(exc).__name__)
        return False


def _probe_vector_size(embeddings: GoogleGenerativeAIEmbeddings) -> int:
    """Embed one short probe string once to discover the model's vector dimension."""
    vector = embeddings.embed_query("dimension probe")
    if not vector:
        raise ValueError("Embedding model returned an empty probe vector.")
    return len(vector)


def ensure_collection(
    client: QdrantClient | None = None,
    embeddings: GoogleGenerativeAIEmbeddings | None = None,
    collection_name: str | None = None,
) -> QdrantVectorStore:
    """Ensure the Qdrant collection and payload indexes exist, returning a vector store."""
    qdrant_client = client if client is not None else get_qdrant_client()
    embed_model = embeddings if embeddings is not None else get_embeddings(task_type=QUERY_TASK_TYPE)
    name = collection_name or get_qdrant_collection()

    if not qdrant_client.collection_exists(name):
        vector_size = _probe_vector_size(embed_model)
        qdrant_client.create_collection(
            collection_name=name,
            vectors_config=models.VectorParams(
                size=vector_size,
                distance=models.Distance.COSINE,
            ),
        )
        for field in PAYLOAD_INDEX_FIELDS:
            qdrant_client.create_payload_index(
                collection_name=name,
                field_name=f"{METADATA_PAYLOAD_KEY}.{field}",
                field_schema=models.PayloadSchemaType.KEYWORD,
            )

    return QdrantVectorStore(
        client=qdrant_client,
        collection_name=name,
        embedding=embed_model,
        metadata_payload_key=METADATA_PAYLOAD_KEY,
    )
