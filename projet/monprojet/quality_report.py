"""Generation du rapport JSON de qualite."""
import json
from pathlib import Path
import pandas as pd
from monprojet.cleaning import temporal_anomalies

def build_quality_report(raw, final, cleaning_stats, validation, duration_seconds):
    timestamps = pd.to_datetime(final["timestamp"], errors="coerce")
    return {"initial_observations": int(len(raw)), "final_observations": int(len(final)), "column_count": int(len(final.columns)), "duplicates": int(cleaning_stats.get("duplicates", 0)), "missing_values": {c: int(v) for c, v in final.isna().sum().items()}, "anomalies_detected": int(temporal_anomalies(final).sum()), "time_period": {"start": timestamps.min().isoformat(), "end": timestamps.max().isoformat()}, "building_count": int(final["building_id"].nunique()), "validation": validation, "cleaning": cleaning_stats, "duration_seconds": round(float(duration_seconds), 3)}

def write_quality_report(report, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
