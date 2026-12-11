from __future__ import annotations

import sys
from pathlib import Path

try:
    from .search import open_database, search
except ImportError:  # Allows: python search/app.py
    from search import open_database, search


DATABASE = Path(__file__).resolve().parents[1] / "data" / "datascout.db"


def print_results(results) -> None:
    if not results:
        print("No matching datasets found.")
        return

    for number, result in enumerate(results, 1):
        summary = " ".join(result.description.split())[:180]
        print(f"\n{number}. {result.title}")
        print(f"   Source: {result.source} | Score: {result.score:.2f}")
        if summary:
            print(f"   {summary}")
        print(f"   {result.url}")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not DATABASE.exists():
        print("Database not found. Run: python crawler/crawler.py")
        return

    print("Data Scout - local dataset search")
    query = input("Which dataset do you want to search for? ").strip()
    if not query:
        print("Please enter at least one search term.")
        return

    try:
        answer = input("How many results would you like? [10] ").strip()
        limit = int(answer) if answer else 10
        if not 1 <= limit <= 100:
            raise ValueError
    except ValueError:
        print("Please enter a whole number from 1 to 100.")
        return

    connection = open_database(DATABASE)
    try:
        print_results(search(connection, query, limit))
    finally:
        connection.close()


if __name__ == "__main__":
    main()
