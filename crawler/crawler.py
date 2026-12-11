from __future__ import annotations

import argparse
import base64
import json
import os
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE = ROOT / "data" / "datascout.db"
TOPICS = (
    "healthcare", "finance", "sports", "education", "climate weather",
    "transportation", "computer vision", "natural language processing",
    "audio speech", "agriculture", "business marketing",
    "government public data", "cybersecurity", "social media", "science research",
)

SCHEMA = """
PRAGMA journal_mode = WAL;
CREATE TABLE IF NOT EXISTS datasets (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL,
    source_id TEXT NOT NULL,
    owner TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    tags_text TEXT NOT NULL DEFAULT '',
    tags_json TEXT NOT NULL DEFAULT '[]',
    url TEXT NOT NULL,
    license TEXT NOT NULL DEFAULT '',
    downloads INTEGER NOT NULL DEFAULT 0,
    likes INTEGER NOT NULL DEFAULT 0,
    usability_rating REAL NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT '',
    crawled_at TEXT NOT NULL,
    raw_json TEXT NOT NULL DEFAULT '{}',
    UNIQUE(source, source_id)
);
CREATE TABLE IF NOT EXISTS crawl_checkpoints (
    collection TEXT NOT NULL,
    topic TEXT NOT NULL,
    source TEXT NOT NULL,
    requested INTEGER NOT NULL,
    completed_at TEXT NOT NULL,
    PRIMARY KEY(collection, topic, source)
);
CREATE VIRTUAL TABLE IF NOT EXISTS datasets_fts USING fts5(
    title, description, tags_text,
    content='datasets', content_rowid='id',
    tokenize='porter unicode61 remove_diacritics 2'
);
CREATE TRIGGER IF NOT EXISTS datasets_ai AFTER INSERT ON datasets BEGIN
  INSERT INTO datasets_fts(rowid, title, description, tags_text)
  VALUES (new.id, new.title, new.description, new.tags_text);
END;
CREATE TRIGGER IF NOT EXISTS datasets_ad AFTER DELETE ON datasets BEGIN
  INSERT INTO datasets_fts(datasets_fts, rowid, title, description, tags_text)
  VALUES ('delete', old.id, old.title, old.description, old.tags_text);
END;
CREATE TRIGGER IF NOT EXISTS datasets_au AFTER UPDATE ON datasets BEGIN
  INSERT INTO datasets_fts(datasets_fts, rowid, title, description, tags_text)
  VALUES ('delete', old.id, old.title, old.description, old.tags_text);
  INSERT INTO datasets_fts(rowid, title, description, tags_text)
  VALUES (new.id, new.title, new.description, new.tags_text);
END;
"""


class ApiError(RuntimeError):
    pass


def load_env() -> None:
    path = ROOT / ".env"
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip().strip("'\"")
        os.environ.setdefault(key.strip(), value)


def open_database(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.executescript(SCHEMA)
    return connection


def get_json(url: str, headers: dict[str, str] | None = None):
    request = Request(url, headers={"User-Agent": "DataScout410/0.1", **(headers or {})})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8")), dict(response.headers)
        except HTTPError as error:
            if error.code == 429 and attempt < 2:
                time.sleep(2 * (attempt + 1))
                continue
            raise ApiError(f"HTTP {error.code} from {url}") from error
        except (URLError, TimeoutError) as error:
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
                continue
            raise ApiError(f"Network error from {url}: {error}") from error
    raise ApiError(f"Request failed: {url}")


def now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def huggingface_records(query: str, limit: int, delay: float):
    remaining, cursor = limit, None
    token = os.getenv("HF_TOKEN")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    while remaining > 0:
        params = {
            "search": query, "limit": min(remaining, 100),
            "sort": "downloads", "direction": "-1", "full": "true",
        }
        if cursor:
            params["cursor"] = cursor
        body, response_headers = get_json(
            "https://huggingface.co/api/datasets?" + urlencode(params), headers
        )
        if not isinstance(body, list) or not body:
            break
        for item in body[:remaining]:
            dataset_id = str(item.get("id") or "")
            tags = [tag for tag in item.get("tags", []) if isinstance(tag, str)]
            card = item.get("cardData") or {}
            yield {
                "source": "huggingface",
                "source_id": dataset_id,
                "owner": dataset_id.split("/", 1)[0] if "/" in dataset_id else "",
                "title": dataset_id,
                "description": str(item.get("description") or card.get("description") or "")[:4000],
                "tags": tags,
                "url": f"https://huggingface.co/datasets/{dataset_id}",
                "license": str(card.get("license") or ""),
                "downloads": int(item.get("downloads") or 0),
                "likes": int(item.get("likes") or 0),
                "usability_rating": 0.0,
                "updated_at": str(item.get("lastModified") or ""),
                "crawled_at": now(),
                "raw": item,
            }
            remaining -= 1
        link = response_headers.get("Link", response_headers.get("link", ""))
        cursor = None
        for part in link.split(","):
            if 'rel="next"' in part:
                target = part[part.find("<") + 1:part.find(">")]
                cursor = (parse_qs(urlparse(target).query).get("cursor") or [None])[0]
        if not cursor:
            break
        time.sleep(delay)


def kaggle_records(query: str, limit: int, delay: float):
    username, key = os.getenv("KAGGLE_USERNAME"), os.getenv("KAGGLE_KEY")
    if not username or not key:
        raise RuntimeError("Add KAGGLE_USERNAME and KAGGLE_KEY to .env first.")
    auth = base64.b64encode(f"{username}:{key}".encode()).decode()
    headers = {"Authorization": f"Basic {auth}"}
    remaining, page = limit, 1
    while remaining > 0:
        params = {
            "search": query, "sortBy": "updated",
            "page": page, "pageSize": min(remaining, 20),
        }
        body, _ = get_json(
            "https://www.kaggle.com/api/v1/datasets/list?" + urlencode(params), headers
        )
        if not isinstance(body, list) or not body:
            break
        for item in body[:remaining]:
            ref = str(item.get("ref") or "")
            tags = [str(tag.get("name") or "") for tag in item.get("tags", [])]
            yield {
                "source": "kaggle",
                "source_id": ref,
                "owner": ref.split("/", 1)[0] if "/" in ref else "",
                "title": str(item.get("title") or ref),
                "description": str(item.get("subtitle") or item.get("description") or "")[:4000],
                "tags": [tag for tag in tags if tag],
                "url": f"https://www.kaggle.com/datasets/{ref}",
                "license": str(item.get("licenseName") or ""),
                "downloads": int(item.get("downloadCount") or 0),
                "likes": int(item.get("voteCount") or 0),
                "usability_rating": float(item.get("usabilityRating") or 0),
                "updated_at": str(item.get("lastUpdated") or ""),
                "crawled_at": now(),
                "raw": item,
            }
            remaining -= 1
        page += 1
        if remaining:
            time.sleep(delay)


def save_records(connection: sqlite3.Connection, records) -> int:
    sql = """
    INSERT INTO datasets (
      source, source_id, owner, title, description, tags_text, tags_json,
      url, license, downloads, likes, usability_rating, updated_at, crawled_at, raw_json
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(source, source_id) DO UPDATE SET
      title=excluded.title, description=excluded.description,
      tags_text=excluded.tags_text, tags_json=excluded.tags_json,
      url=excluded.url, downloads=excluded.downloads, likes=excluded.likes,
      usability_rating=excluded.usability_rating, updated_at=excluded.updated_at,
      crawled_at=excluded.crawled_at, raw_json=excluded.raw_json
    """
    count = 0
    for record in records:
        tags = record["tags"]
        connection.execute(sql, (
            record["source"], record["source_id"], record["owner"], record["title"],
            record["description"], " ".join(tags), json.dumps(tags), record["url"],
            record["license"], record["downloads"], record["likes"],
            record["usability_rating"], record["updated_at"], record["crawled_at"],
            json.dumps(record["raw"]),
        ))
        count += 1
        if count % 50 == 0:
            connection.commit()
    connection.commit()
    return count


def completed(connection, topic: str, source: str, requested: int) -> bool:
    row = connection.execute(
        "SELECT requested FROM crawl_checkpoints WHERE collection='major-topics' AND topic=? AND source=?",
        (topic, source),
    ).fetchone()
    return bool(row and row["requested"] >= requested)


def checkpoint(connection, topic: str, source: str, requested: int) -> None:
    with connection:
        connection.execute(
            """INSERT INTO crawl_checkpoints(collection, topic, source, requested, completed_at)
               VALUES ('major-topics', ?, ?, ?, ?)
               ON CONFLICT(collection, topic, source) DO UPDATE SET
               requested=excluded.requested, completed_at=excluded.completed_at""",
            (topic, source, requested, now()),
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Download and index dataset metadata")
    parser.add_argument("--db", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--per-topic", type=int, default=900)
    parser.add_argument("--delay", type=float, default=0.15)
    args = parser.parse_args()
    load_env()
    connection = open_database(args.db)
    per_source = max(1, args.per_topic // 2)

    for topic in TOPICS:
        sources = (
            ("huggingface", lambda: huggingface_records(topic, per_source, args.delay)),
            ("kaggle", lambda: kaggle_records(topic, per_source, args.delay)),
        )
        for source, records in sources:
            if completed(connection, topic, source, per_source):
                print(f"{topic} / {source}: already complete")
                continue
            try:
                count = save_records(connection, records())
            except ApiError as error:
                print(f"{topic} / {source}: partial crawl stopped ({error})")
                continue
            checkpoint(connection, topic, source, per_source)
            print(f"{topic} / {source}: processed {count}")

    total = connection.execute("SELECT COUNT(*) FROM datasets").fetchone()[0]
    print(f"Database ready with {total} unique datasets: {args.db}")
    connection.close()


if __name__ == "__main__":
    main()
