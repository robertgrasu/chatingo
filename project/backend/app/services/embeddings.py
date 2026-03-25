import chromadb

from app.config import settings
from app.services.openai_client import get_embedding

_client = None
_collection = None


def get_chroma_client():
    global _client
    if _client is None:
        _client = chromadb.PersistentClient(path=settings.CHROMA_PERSIST_DIR)
    return _client


def get_collection():
    global _collection
    if _collection is None:
        client = get_chroma_client()
        _collection = client.get_or_create_collection(
            name="knowledge_base",
            metadata={"hnsw:space": "cosine"},
        )
    return _collection


def add_chunks(
    chunks: list[str],
    document_id: str,
    category_id: str,
    filename: str,
    bot_id: str = "bot_123",
) -> int:
    collection = get_collection()

    ids = []
    embeddings = []
    metadatas = []
    documents = []

    for i, chunk in enumerate(chunks):
        chunk_id = f"{document_id}_chunk_{i}"
        embedding = get_embedding(chunk)

        ids.append(chunk_id)
        embeddings.append(embedding)
        metadatas.append(
            {
                "document_id": document_id,
                "category_id": category_id,
                "filename": filename,
                "chunk_index": i,
                "bot_id": bot_id,
            }
        )
        documents.append(chunk)

    if ids:
        collection.add(
            ids=ids,
            embeddings=embeddings,
            metadatas=metadatas,
            documents=documents,
        )

    return len(ids)


def search_similar(query: str, top_k: int = 3, bot_id: str = None) -> list[dict]:
    collection = get_collection()

    if collection.count() == 0:
        return []

    query_embedding = get_embedding(query)

    where_filter = {"bot_id": bot_id} if bot_id else None

    # Chroma can't return more results than the collection holds
    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=min(top_k, collection.count()),
        include=["documents", "metadatas", "distances"],
        where=where_filter,
    )

    matches = []
    for i in range(len(results["ids"][0])):
        distance = results["distances"][0][i]
        # Chroma returns cosine distance (0 is identical, 2 is opposite), so flip it into a similarity score
        similarity = 1 - distance
        # Below this the chunk is usually unrelated and only confuses the model
        if similarity >= 0.35:
            matches.append(
                {
                    "text": results["documents"][0][i],
                    "metadata": results["metadatas"][0][i],
                    "similarity": similarity,
                }
            )

    return matches


def delete_document_chunks(document_id: str):
    collection = get_collection()

    results = collection.get(where={"document_id": document_id})

    if results["ids"]:
        collection.delete(ids=results["ids"])


def delete_bot_chunks(bot_id: str):
    collection = get_collection()
    results = collection.get(where={"bot_id": bot_id})
    if results["ids"]:
        collection.delete(ids=results["ids"])


def migrate_chunks_add_bot_id(default_bot_id: str = "bot_123"):
    """Backfills bot_id on chunks stored before multi-bot support existed."""
    collection = get_collection()
    if collection.count() == 0:
        return 0
    all_items = collection.get(include=["metadatas"])
    ids_to_update = []
    metadatas_to_update = []
    for i, meta in enumerate(all_items["metadatas"]):
        if "bot_id" not in meta:
            meta["bot_id"] = default_bot_id
            ids_to_update.append(all_items["ids"][i])
            metadatas_to_update.append(meta)
    if ids_to_update:
        collection.update(ids=ids_to_update, metadatas=metadatas_to_update)
    return len(ids_to_update)
