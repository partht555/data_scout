from __future__ import annotations

import json
import math
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path


TOKEN_RE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_+-]*")


@dataclass
class SearchResult:
    source: str
    title: str
    description: str
    url: str
    score: float


def open_database(path: str | Path) -> sqlite3.Connection:
    """Open the database created by crawler.py."""
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    return connection


def query_terms(query: str) -> list[str]:
    """Turn a natural-language query into unique lowercase search terms."""
    return list(
        dict.fromkeys(
            token.lower() for token in TOKEN_RE.findall(query) if len(token) > 1
        )
    )


def search(connection: sqlite3.Connection, query: str, limit: int = 10) -> list[SearchResult]:
    terms = query_terms(query)
    if not terms:
        return []

    # SQLite FTS5 uses its inverted index to retrieve and BM25 rank candidates
    fts_query = " OR ".join(f'"{term}"' for term in terms)
    rows = connection.execute(
        """
        SELECT d.*, bm25(datasets_fts, 8.0, 3.0, 5.0) AS lexical_rank
        FROM datasets_fts
        JOIN datasets d ON d.id = datasets_fts.rowid
        WHERE datasets_fts MATCH ?
        ORDER BY lexical_rank
        LIMIT 200
        """,
        (fts_query,),
    )

    results = []
    complete_query = query.lower().strip()
    for row in rows:
        title = row["title"].lower()
        description = row["description"].lower()
        tags = [tag.lower() for tag in json.loads(row["tags_json"])]
        title_hits = sum(term in title for term in terms)
        tag_hits = sum(any(term in tag for tag in tags) for term in terms)
        phrase_bonus = 2.0 if complete_query in f"{title} {description}" else 0.0
        bm25_score = max(0.0, -float(row["lexical_rank"]))
        popularity = math.log10(int(row["downloads"]) + 1) * 0.08
        quality = float(row["usability_rating"]) * 0.35
        score = (
            bm25_score
            + title_hits * 1.5
            + tag_hits * 0.8
            + phrase_bonus
            + popularity
            + quality
        )
        results.append(
            SearchResult(
                source=row["source"],
                title=row["title"],
                description=row["description"],
                url=row["url"],
                score=score,
            )
        )

    return sorted(results, key=lambda item: (-item.score, item.title.lower()))[:limit]
