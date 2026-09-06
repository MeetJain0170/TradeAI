"""Preload the pinned local RAG models into the shared Hugging Face cache."""

from __future__ import annotations

import gc
import sys
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[1]

if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))


def main() -> None:
    from config.settings import get_settings

    settings = get_settings()

    from sentence_transformers import CrossEncoder, SentenceTransformer

    print(f"Loading embedding model: {settings.RAG_EMBEDDING_MODEL}")
    embedding_model = SentenceTransformer(
        settings.RAG_EMBEDDING_MODEL,
        device="cpu",
    )
    del embedding_model
    gc.collect()

    print(f"Loading reranker model: {settings.RAG_RERANKER_MODEL}")
    reranker_model = CrossEncoder(
        settings.RAG_RERANKER_MODEL,
        device="cpu",
    )
    del reranker_model
    gc.collect()

    print("TradeAI RAG models are cached successfully.")


if __name__ == "__main__":
    main()
