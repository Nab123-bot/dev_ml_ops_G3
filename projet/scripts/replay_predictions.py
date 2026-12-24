"""Rejoue des jours reels de BDG2 a travers l'API, pour alimenter le suivi de performance.

python scripts/replay_predictions.py --start 2017-12-01 --end 2017-12-31

Chaque prevision n'utilise que les 14 jours precedents. L'API journalise les 24 heures prevues, que
monitoring.drift.report compare ensuite aux mesures BDG2. Ce sont de vraies previsions sur de vraies
mesures passees : un rejeu, pas du trafic d'utilisateurs.
"""

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.smoke_test import addresses


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--start", type=date.fromisoformat, required=True)
    parser.add_argument("--end", type=date.fromisoformat, required=True)
    parser.add_argument("--building", action="append", help="defaut : tous les batiments")
    args = parser.parse_args(argv)
    api = addresses()["API"]
    with httpx.Client(timeout=120, trust_env=False) as http:
        rows = http.get(f"{api}/buildings").raise_for_status().json()["buildings"]
        names = args.building or [row["building_id"] for row in rows]
        days = [args.start + timedelta(days=n) for n in range((args.end - args.start).days + 1)]

        def one(task) -> int:
            name, day = task
            history = http.get(f"{api}/data/history", params={
                "building_id": name, "start_date": str(day - timedelta(days=14)),
                "end_date": str(day - timedelta(days=1))}).raise_for_status().json()["data"]  # fmt: skip
            if not history:
                return 0
            payload = {"building_id": name, "forecast_date": str(day), "history": history}
            return http.post(f"{api}/predict", json=payload).status_code

        with ThreadPoolExecutor(2) as pool:
            codes = list(pool.map(one, [(name, day) for name in names for day in days]))
    print(f"{codes.count(200)} previsions de 24 h journalisees sur {len(codes)} demandees "
          f"({codes.count(0)} sans historique, {len(codes) - codes.count(200) - codes.count(0)} refusees).")  # fmt: skip
    return int(any(code not in (0, 200) for code in codes))


if __name__ == "__main__":
    raise SystemExit(main())
