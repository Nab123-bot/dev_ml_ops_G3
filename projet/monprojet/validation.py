"""Contrat executable Pandera pour les donnees preparees."""
import pandera.pandas as pa
ENERGY_SCHEMA = pa.DataFrameSchema({
    "timestamp": pa.Column(pa.DateTime, nullable=False),
    "building_id": pa.Column(str, checks=pa.Check.str_matches(r"^[A-Za-z0-9_-]+$"), nullable=False),
    "meter_reading": pa.Column(float, checks=pa.Check.ge(0), nullable=False, coerce=True),
}, checks=pa.Check(lambda df: ~df.duplicated(["timestamp", "building_id"]).any(), error="La cle (timestamp, building_id) doit etre unique"), strict=False, coerce=True)

def validate_energy_data(frame):
    validated = ENERGY_SCHEMA.validate(frame, lazy=True)
    if not validated.empty:
        ordered = validated.sort_values(["building_id", "timestamp"]).groupby("building_id")["timestamp"]
        if not ordered.apply(lambda values: values.is_monotonic_increasing).all():
            raise ValueError("Les horodatages ne sont pas chronologiques par batiment.")
    return validated
