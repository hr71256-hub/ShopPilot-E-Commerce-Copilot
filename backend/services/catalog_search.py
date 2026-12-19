"""Hybrid catalog search over descriptions and current inventory records."""

import logging
import re
import sqlite3
from pathlib import Path
from threading import Lock

import numpy as np

from backend.services.analytics import analytics_service

MODEL_NAME = "BAAI/bge-small-en-v1.5"
logger = logging.getLogger(__name__)
IGNORED_WORDS = set(
    "a an and are can could do for from give have i in is it list me my need of on or "
    "our please put search show some tell the there these that to use want with which "
    "what would you find product products item items catalog something looking".split()
)


def tokenize(text):
    return {
        word[:-1] if len(word) > 4 and word.endswith("s") else word
        for word in re.findall(r"[^\W\d_]{3,}", text.casefold())
        if word not in IGNORED_WORDS
    }


class CatalogSearch:
    def __init__(self):
        self._lock = Lock()
        self._encoder = None
        self._model_attempted = False
        self._documents = ()
        self._vectors = None
        self._query_vectors = {}
        self._cache_path = Path(__file__).resolve().parents[2] / ".cache" / "catalog_vectors.sqlite3"

    def is_available(self):
        return self._encoder is not None

    def _similarities(self, query, documents):
        with self._lock:
            if not self._model_attempted:
                self._model_attempted = True
                try:
                    from fastembed import TextEmbedding

                    self._encoder = TextEmbedding(model_name=MODEL_NAME, threads=2)
                except Exception as exc:
                    logger.warning("Local embeddings unavailable (%s). Using keyword search.", type(exc).__name__)
            if self._encoder is None:
                return None

            try:
                if documents != self._documents:
                    self._cache_path.parent.mkdir(parents=True, exist_ok=True)
                    with sqlite3.connect(self._cache_path) as connection:
                        connection.execute("CREATE TABLE IF NOT EXISTS embeddings (model TEXT, document TEXT, vector BLOB, PRIMARY KEY(model, document))")
                        stored = {
                            text: np.frombuffer(vector, dtype=np.float32)
                            for text, vector in connection.execute(
                                "SELECT document, vector FROM embeddings WHERE model = ?", (MODEL_NAME,)
                            )
                        }
                        missing = list(dict.fromkeys(text for text in documents if text not in stored))
                        if missing:
                            vectors = list(self._encoder.passage_embed(missing))
                            for text, vector in zip(missing, vectors):
                                stored[text] = np.asarray(vector, dtype=np.float32)
                                connection.execute(
                                    "INSERT OR REPLACE INTO embeddings VALUES (?, ?, ?)",
                                    (MODEL_NAME, text, stored[text].tobytes()),
                                )
                        self._vectors = np.stack([stored[text] for text in documents])
                        self._documents = documents
                if query not in self._query_vectors:
                    if len(self._query_vectors) >= 128:
                        self._query_vectors.clear()
                    self._query_vectors[query] = next(self._encoder.query_embed(query))
                vector = self._query_vectors[query]
                denominator = np.linalg.norm(self._vectors, axis=1) * np.linalg.norm(vector)
                return (self._vectors @ vector) / np.maximum(denominator, 1e-8)
            except Exception as exc:
                logger.warning("Local search failed (%s). Using keyword search.", type(exc).__name__)
                return None

    def search(self, query, top_k=5, products=None):
        if products is None:
            products = analytics_service.get_enriched_products()
        query = query.strip()
        if not query or top_k < 1 or not products:
            return []

        # Exact IDs win, including the legacy IDs used by existing CSVs.
        exact_ids = [
            product for product in products
            if re.search(r"(?<![\w-])" + re.escape(product["product_id"]) + r"(?![\w-])", query, re.I)
        ]
        if exact_ids:
            return [dict(product, match_type="exact", semantic_score=None) for product in exact_ids[:top_k]]

        terms = tokenize(query)
        if not terms:
            return []
        documents = tuple(
            " ".join((p["name"], p["category"], p["supplier"], p.get("description") or ""))
            for p in products
        )
        similarities = self._similarities(query, documents)
        ranked = []
        for index, (product, document) in enumerate(zip(products, documents)):
            name_overlap = len(terms & tokenize(product["name"]))
            overlap = len(terms & tokenize(document))
            score = float(similarities[index]) if similarities is not None else None
            exact_name = product["name"].casefold() in query.casefold()
            if not exact_name and (
                (score is None and not overlap) or
                (score is not None and score < (0.59 if overlap else 0.63))
            ):
                continue
            rank = (score or 0) + 0.20 * overlap / len(terms) + 0.12 * name_overlap / len(terms)
            ranked.append((exact_name, rank, index, score))
        ranked.sort(key=lambda hit: (hit[0], hit[1]), reverse=True)
        if not ranked:
            return []
        best_similarity = max((score for _, _, _, score in ranked if score is not None), default=None)
        if best_similarity is not None:
            ranked = [hit for hit in ranked if hit[0] or hit[3] >= best_similarity - 0.07]
        return [
            dict(
                products[index],
                match_type="exact" if exact else "hybrid" if score is not None else "keyword",
                semantic_score=round(score, 4) if score is not None else None,
            )
            for exact, rank, index, score in ranked[:top_k]
        ]


catalog_search = CatalogSearch()
