"""Initialise la base de la plateforme et affiche l'état des données de démonstration.

Usage :
    python scripts/init_demo.py            # crée les données si nécessaire
    python scripts/init_demo.py --reset    # réinitialise complètement
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


import argparse
from collections import Counter

from config.settings import PLATFORM_DB_PATH
from istai.database import test_cases as test_repo
from istai.database import user_stories as story_repo
from istai.database.connection import connect, init_db
from istai.database.seed import seed_demo_data


def main() -> int:
    parser = argparse.ArgumentParser(description="Initialisation des données de démonstration")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="efface les données existantes puis réinsère la démonstration",
    )
    args = parser.parse_args()

    init_db()
    conn = connect()
    try:
        inserted = seed_demo_data(conn, force=args.reset)
        conn.commit()

        stories = story_repo.list_user_stories(conn)
        cases = test_repo.list_test_cases(conn)
        statuses = Counter(case["status"] for case in cases)
        per_story = Counter(case["user_story_id"] for case in cases)
        suites = Counter(suite for case in cases for suite in case["suites"])

        print(f"Base de la plateforme : {PLATFORM_DB_PATH}")
        print(f"Insertion effectuée   : {'oui' if inserted else 'non (déjà initialisée)'}")
        print(f"User Stories          : {len(stories)}")
        print(f"Cas de test           : {len(cases)}")
        print(f"  - validés           : {statuses.get('validated', 0)}")
        print(f"  - à valider         : {statuses.get('generated', 0)}")
        print(f"  - refusés           : {statuses.get('rejected', 0)}")
        print(f"  - automatisés       : {sum(1 for c in cases if c['automation_id'])}")
        print("Cas par User Story    : " + ", ".join(f"{k}={v}" for k, v in sorted(per_story.items())))
        print("Cas par suite         : " + ", ".join(f"{k}={v}" for k, v in sorted(suites.items())))
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
