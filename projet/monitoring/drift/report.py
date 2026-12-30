"""Produit les rapports de derive et de performance (JSON et Markdown).

python -m monitoring.drift.report
python -m monitoring.drift.report --observations nouvelles_mesures.parquet --current-start 2018-01-01

Reference : periode d'entrainement du champion, restreinte aux memes batiments et, par defaut, aux memes
mois que la periode analysee (sinon l'hiver compare a l'annee entiere serait toujours une "derive").
Code retour : 0 si rien d'anormal, 2 si une derive importante ou une deterioration est constatee.
"""

from __future__ import annotations

import argparse
import json
import warnings
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from monitoring.drift import detector, performance
from monitoring.settings import load_thresholds, monitoring_dir
from monprojet.data import load_data
from monprojet.features import build_features


def write_json(path: Path, content: dict) -> None:
    """Ecriture atomique : l'API peut lire le fichier a tout moment."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(content, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    temporary.replace(path)


def windows(
    frame: pd.DataFrame,
    train_end: pd.Timestamp,
    start: pd.Timestamp,
    end: pd.Timestamp | None,
    same_months: bool,
) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    """Retourne (reference, courant, remarques). La reference precede toujours la periode analysee."""
    notes = []
    current = frame[frame.timestamp >= start]
    if end is not None:
        current = current[current.timestamp <= end]
    if current.empty:
        raise ValueError("Aucune observation dans la periode analysee.")
    reference = frame[(frame.timestamp <= train_end) & (frame.timestamp < start)]
    unknown = sorted(set(current.building_id) - set(reference.building_id))
    if unknown:
        notes.append(f"Batiments sans reference : {', '.join(map(str, unknown))}")
    known = reference[reference.building_id.isin(current.building_id.unique())]
    reference = known if len(known) else reference
    if same_months:
        seasonal = reference[reference.timestamp.dt.month.isin(current.timestamp.dt.month.unique())]
        if len(seasonal) >= detector.MIN_ROWS:
            reference = seasonal
        else:
            notes.append("Mois absents de la reference : comparaison a toute la periode d'entrainement")
    if reference.empty:
        raise ValueError("Aucune donnee de reference anterieure a la periode analysee.")
    return reference, current, notes


def champion_reference_mae(
    champion, frame: pd.DataFrame, buildings, window: tuple[pd.Timestamp, pd.Timestamp]
) -> float | None:
    """MAE du champion sur SA periode de test, pour les memes batiments.

    La MAE globale serait trompeuse : un grand batiment a mecaniquement une erreur en kWh plus elevee.
    """
    rows = frame[frame.timestamp.between(*window) & frame.building_id.isin(buildings)]
    if rows.empty:
        return None
    predicted = champion.model.predict(rows[champion.input_schema["features"]])
    return float((rows["meter_reading"] - predicted).abs().mean())


def build_reports(
    champion,
    observations: pd.DataFrame,
    predictions: pd.DataFrame,
    limits: dict,
    train_end: pd.Timestamp,
    test_window: tuple[pd.Timestamp, pd.Timestamp],
    start: pd.Timestamp,
    end: pd.Timestamp | None = None,
    same_months: bool = True,
) -> tuple[dict, dict]:
    now = datetime.now(UTC)
    stamp = {
        "generated_at": now.isoformat(timespec="seconds"),
        "generated_at_unix": now.timestamp(),
        "model_version": champion.version,
        "thresholds": limits,
    }
    frame = build_features(observations, daily=True)
    reference, current, notes = windows(frame, train_end, start, end, same_months)
    data = detector.data_drift(reference, current, limits)

    names = champion.input_schema["features"]
    baseline = pd.Series(champion.model.predict(reference[names]))
    mine = predictions[predictions.model_version.astype(str) == str(champion.version)]
    logged = mine[mine.timestamp >= start]
    if end is not None:
        logged = logged[logged.timestamp <= end]
    # Quelques jours d'un seul batiment ne decrivent pas une distribution.
    if len(logged) >= limits["min_matched_hours"]:
        served, source = logged["prediction"], "journal de l'API"
        # Memes batiments des deux cotes : sinon la composition du parc passerait pour une derive.
        subset = reference[reference.building_id.isin(logged.building_id.unique())]
        if len(subset):
            baseline = pd.Series(champion.model.predict(subset[names]))
    else:
        served, source = (
            pd.Series(champion.model.predict(current[names])),
            "champion applique aux observations",
        )
    predicted = {**detector.prediction_drift(baseline, served, limits), "source": source}

    buildings = performance.match(logged, observations).building_id.unique()
    reference_mae = champion_reference_mae(champion, frame, buildings, test_window)
    result = performance.evaluate(logged, observations, limits, reference_mae)
    result["reference_mae"] = reference_mae
    concept = performance.concept_drift(result, data["detected"])
    drift = {
        **stamp,
        "reference": {"rows": len(reference), "start": str(reference.timestamp.min()),
                      "end": str(reference.timestamp.max()), "same_months": same_months},
        "current": {"rows": len(current), "start": str(current.timestamp.min()),
                    "end": str(current.timestamp.max())},
        "notes": notes,
        "data_drift": data,
        "prediction_drift": predicted,
        "concept_drift": concept,
    }  # fmt: skip
    return drift, {**stamp, **result}


def to_markdown(drift: dict, result: dict) -> str:
    def number(value) -> str:
        return "n. d." if value is None else f"{value:.4f}"

    lines = [
        f"# Rapport de monitoring du {drift['generated_at']}", "",
        f"Champion version {drift['model_version']}. Reference : {drift['reference']['start']} a "
        f"{drift['reference']['end']} ({drift['reference']['rows']} lignes). Periode analysee : "
        f"{drift['current']['start']} a {drift['current']['end']} ({drift['current']['rows']} lignes).", "",
        *[f"- {note}" for note in drift["notes"]], "",
        "| Controle | Etat |", "|---|---|",
        f"| Data Drift | {drift['data_drift']['status']} "
        f"(part : {number(drift['data_drift']['drifted_share'])}) |",
        f"| Prediction Drift | {drift['prediction_drift']['status']} "
        f"(PSI : {number(drift['prediction_drift']['psi'])}) |",
        f"| Concept Drift | {drift['concept_drift']['status']} : {drift['concept_drift']['reason']} |",
        f"| Performance | {result['status']} |", "",
        "Une derive de distribution ne prouve pas une baisse de performance.", "",
        "## Variables", "", "| Variable | PSI | KS | Manquant ref. | Manquant act. | Derive |",
        "|---|---:|---:|---:|---:|---|",
    ]  # fmt: skip
    for row in drift["data_drift"]["features"]:
        verdict = {True: ", ".join(row["reasons"]), False: "non", None: "non evaluable"}[row["drifted"]]
        lines.append(f"| {row['feature']} | {number(row['psi'])} | {number(row['ks'])} | "
                     f"{number(row['missing_reference'])} | {number(row['missing_current'])} | {verdict} |")  # fmt: skip
    lines += ["", "## Performance sur valeurs reelles", "",
              f"{result['matched_hours']} heures appariees, {result['unmatched_hours']} sans mesure.", ""]  # fmt: skip
    if result["metrics"]:
        lines += ["| Metrique | Valeur |", "|---|---:|"]
        lines += [f"| {name} | {number(value)} |" for name, value in result["metrics"].items()]
    return "\n".join(lines) + "\n"


def save(drift: dict, result: dict, directory: Path) -> Path:
    """Un rapport horodate est conserve pour l'audit ; `*_latest.json` alimente Prometheus."""
    stamp = drift["generated_at"].replace(":", "").replace("+0000", "Z")
    for name, content in (("drift", drift), ("performance", result)):
        write_json(directory / f"{name}_{stamp}.json", content)
        write_json(directory / f"{name}_latest.json", content)
    path = directory / f"rapport_{stamp}.md"
    path.write_text(to_markdown(drift, result), encoding="utf-8")
    return path


def main(argv=None) -> int:
    from monprojet.mlops.registry import load_model
    from monprojet.mlops.tracking import read_json

    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--observations", help="CSV ou Parquet au format prepare ; defaut : donnees DVC")
    parser.add_argument("--current-start", help="defaut : lendemain de la fin de validation du champion")
    parser.add_argument("--current-end")
    parser.add_argument("--all-months", action="store_true", help="reference non saisonniere")
    args = parser.parse_args(argv)

    champion = load_model()
    split = read_json(champion.directory / "model_metadata.json")["split"]
    observations = load_data()
    if args.observations:
        fresh = load_data(args.observations)
        fresh["timestamp"] = pd.to_datetime(fresh["timestamp"])
        # Les nouvelles mesures remplacent les anciennes a cle egale.
        observations = pd.concat([observations, fresh], ignore_index=True)
        observations = observations.drop_duplicates(["building_id", "timestamp"], keep="last")
    start = pd.Timestamp(args.current_start or split[2]["start"])
    end = pd.Timestamp(args.current_end) if args.current_end else None
    predictions = performance.load_predictions(monitoring_dir() / "predictions")
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=UserWarning)
        drift, result = build_reports(
            champion,
            observations,
            predictions,
            load_thresholds(),
            pd.Timestamp(split[0]["end"]),
            (pd.Timestamp(split[2]["start"]), pd.Timestamp(split[2]["end"])),
            start,
            end,
            not args.all_months,
        )
    path = save(drift, result, monitoring_dir() / "reports")
    print(to_markdown(drift, result))
    print(f"Rapport : {path}")
    return 2 if drift["data_drift"]["detected"] or result["degraded"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
