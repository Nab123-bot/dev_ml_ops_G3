"""Exemple d'appel du champion (contrat de la personne 4) ; serveur MLflow et Parquet requis.

python scripts/example_forecast.py [--csv historique.csv]
"""
import argparse
import sys
from pathlib import Path
from time import perf_counter

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from monprojet.data import load_data
from monprojet.mlops.registry import RAW_COLUMNS, load_model

COLUMNS = ["timestamp", "meter_reading", *RAW_COLUMNS]


def example_history(building="Panther_education_Jerome", day="2017-09-18", hours=336) -> pd.DataFrame:
    """Historique minimal utile : colonnes brutes, un batiment, 14 jours avant `day`."""
    data, day = load_data(), pd.Timestamp(day)
    selected = data[(data.building_id == building) & (data.timestamp < day)
                    & (data.timestamp >= day - pd.Timedelta(hours=hours))]
    return selected[COLUMNS].reset_index(drop=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", help="enregistre aussi l'historique d'exemple")
    args = parser.parse_args()
    champion, history = load_model(), example_history()
    if args.csv:
        history.to_csv(args.csv, index=False)
    start = perf_counter()
    forecast = champion.forecast_day(history, "2017-09-18")
    print(f"champion v{champion.version} ; unite {champion.input_schema['unit']} ; "
          f"{len(history)} heures d'historique ; {perf_counter() - start:.3f} s")
    print(forecast.round(2).to_string(index=False))


if __name__ == "__main__":
    main()
