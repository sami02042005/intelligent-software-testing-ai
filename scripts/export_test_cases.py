"""Exporte les cas de test persistés en JSON et CSV.

Usage :
    python scripts/export_test_cases.py
    python scripts/export_test_cases.py --status validated
    python scripts/export_test_cases.py --story US-03
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


import argparse
from pathlib import Path

from config.settings import EXPORTS_DIR
from istai.database.connection import connect, init_db
from istai.database.seed import ensure_seeded
from istai.services import test_case_service as service


def main() -> int:
    parser = argparse.ArgumentParser(description="Export JSON/CSV des cas de test")
    parser.add_argument("--status", choices=["generated", "validated", "rejected", "obsolete"])
    parser.add_argument("--story", help="identifiant de User Story, par exemple US-02")
    parser.add_argument("--suite", choices=["functional", "cross_browser", "responsive", "performance"])
    args = parser.parse_args()

    filters = {
        "status": args.status,
        "story_id": args.story,
        "suite": args.suite,
        "include_obsolete": args.status == "obsolete",
    }

    init_db()
    conn = connect()
    try:
        ensure_seeded(conn)
        conn.commit()
        suffix = "_" + "_".join(str(value) for value in filters.values() if value) if any(
            filters.values()
        ) else ""
        json_path = Path(EXPORTS_DIR) / f"test_cases{suffix}.json"
        csv_path = Path(EXPORTS_DIR) / f"test_cases{suffix}.csv"
        json_path.write_text(service.export_json(conn, **filters), encoding="utf-8")
        csv_path.write_text(service.export_csv(conn, **filters), encoding="utf-8-sig")
        count = len(service.export_rows(conn, **filters))
        print(f"{count} cas de test exportés :")
        print(f"  - {json_path}")
        print(f"  - {csv_path}")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
