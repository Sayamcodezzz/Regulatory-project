"""BGE-small encoder shared by indexing, search and the readiness probe."""
import math
from functools import lru_cache
from threading import Lock

MODEL_ID = "BAAI/bge-small-en-v1.5"
DIMENSIONS = 384
BATCH_SIZE = 16
_model_lock = Lock()


class EmbeddingError(RuntimeError):
    """Safe to expose to clients. Never include input text or credentials."""


@lru_cache(maxsize=1)
def get_embedder():
    try:
        from sentence_transformers import SentenceTransformer
        try:
            # Avoid network checks on subsequent launches with a populated cache.
            return SentenceTransformer(MODEL_ID, device="cpu", local_files_only=True)
        except Exception:
            return SentenceTransformer(MODEL_ID, device="cpu")
    except Exception as exc:
        raise EmbeddingError(
            "BGE model unavailable. Verify backend dependencies, Hugging Face access "
            "and the writable model cache. Run python -m app.embeddings to retry."
        ) from exc


def normalize(row):
    if len(row) != DIMENSIONS:
        raise EmbeddingError("Expected 384 dimensions from BGE-small. Check the model cache.")
    norm = math.hypot(*row)
    if not math.isfinite(norm) or norm == 0:
        raise EmbeddingError("The encoder returned an invalid vector. Check the model cache.")
    return [float(x) / norm for x in row]


def encode(texts):
    vectors = []
    for start in range(0, len(texts), BATCH_SIZE):
        batch = texts[start:start+BATCH_SIZE]
        try:
            with _model_lock:
                model = get_embedder()
                rows = model.encode(batch, batch_size=BATCH_SIZE, normalize_embeddings=True,
                                    show_progress_bar=False, convert_to_numpy=True)
            if len(rows) != len(batch):
                raise EmbeddingError("Incomplete embedding batch. Retry indexing.")
            vectors.extend(normalize(row) for row in rows)
        except EmbeddingError:
            raise
        except Exception as exc:
            raise EmbeddingError("BGE encoding failed. Check model dependencies and available memory.") from exc
    return vectors


if __name__ == "__main__":
    vector = encode(["Study objectives and clinical trial results"])[0]
    print(f"{MODEL_ID} ready, {len(vector)} dimensions")
