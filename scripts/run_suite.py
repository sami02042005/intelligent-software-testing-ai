"""Exécute une des quatre suites depuis la ligne de commande.

Le LLM n'est jamais appelé : seuls les cas déjà validés sont rejoués.

Usage :
    python scripts/run_suite.py --suite functional
    python scripts/run_suite.py --suite cross_browser --browser firefox
    python scripts/run_suite.py --suite performance
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


import argparse

from config.settings import SUITES
from istai.database import runs as run_repo
from istai.database.connection import connect, init_db
from istai.database.seed import ensure_seeded
from istai.services.execution_service import detect_browsers, run_suite, suite_nodes


def main() -> int:
    parser = argparse.ArgumentParser(description="Exécution d'une suite de tests Selenium")
    parser.add_argument("--suite", required=True, choices=list(SUITES))
    parser.add_argument("--browser", default="chrome", choices=["chrome", "firefox"])
    args = parser.parse_args()

    detected = detect_browsers()
    for browser, path in detected.items():
        print(f"Navigateur {browser} : {path or 'non détecté'}")

    init_db()
    conn = connect()
    try:
        ensure_seeded(conn)
        conn.commit()
        nodes = suite_nodes(args.suite)
        print(f"Scénarios de la suite : {len(nodes)}")
        run_id = run_suite(conn, args.suite, browser=args.browser, triggered_by="cli")
        run = run_repo.get_run(conn, run_id)
        print(f"\nExécution #{run_id} — suite {SUITES[args.suite]} — navigateur {args.browser}")
        print(f"Statut  : {run['status']}")
        print(f"Total   : {run['total']} | réussis : {run['passed']} | échecs : {run['failed']} "
              f"| erreurs : {run['errors']} | ignorés : {run['skipped']}")
        print(f"Durée   : {run['duration']:.1f} s")
        print(f"Rapport : data/runs/run_{run_id}.xml")
        print(f"Journal : data/runs/run_{run_id}.log")
        anomalies = [row for row in run_repo.list_anomalies(conn, only_open=True) if row["run_id"] == run_id]
        print(f"Anomalies détectées : {len(anomalies)}")
        for anomaly in anomalies:
            print(f"  - [{anomaly['severity']}] {anomaly['title']}")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
