"""Lectura única al iniciar el proceso. Las fechas internas usan hora de Bogotá."""
import hashlib
import os
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
METRIC = "synthetic_monitoring_visible_stores"
ORIGINAL = "dd9d0f30fb341b101af7a85c183a4f08b0cc355b361539033f7344a0ed696a1e"


def load(path):
    df = pd.read_csv(path, usecols=["timestamp", METRIC, "gap_seconds"])
    if df.empty or df.isna().any().any():
        raise ValueError("CSV vacío o con celdas incompletas")
    if not df.timestamp.astype(str).str.contains(r"(?:Z|[+-]\d\d:\d\d)$", regex=True).all():
        raise ValueError("Cada fecha debe incluir su zona horaria")
    df["timestamp"] = pd.to_datetime(df.timestamp, utc=True).dt.tz_convert("America/Bogota")
    df = df.sort_values("timestamp").set_index("timestamp")
    for col in [METRIC, "gap_seconds"]:
        values = pd.to_numeric(df[col], errors="raise")
        if not (np.isfinite(values) & (values >= 0) & (values % 1 == 0)).all():
            raise ValueError(f"Valores inválidos en {col}")
        df[col] = values.astype("int64")
    if not df.index.is_unique or not df.index.floor("10s").equals(df.index):
        raise ValueError("Se requieren fechas únicas alineadas a 10 segundos")
    gaps = df.index.to_series().diff().dt.total_seconds().fillna(10) - 10
    if not (df.gap_seconds == gaps).all():
        raise ValueError("gap_seconds no coincide con las fechas")
    if (df.index[-1] - df.index[0]).days > 365:
        raise ValueError("El rango supera un año")
    return df[METRIC].reindex(pd.date_range(df.index[0], df.index[-1], freq="10s"))


PATH = Path(os.getenv("CSV_PATH", ROOT / "data" / "availability.csv"))
SERIES = load(PATH)
SOURCE = None
if hashlib.sha256(PATH.read_bytes()).hexdigest() == ORIGINAL:
    SOURCE = dict(files=201, raw_readings=69128, duplicates_removed=1987, unique_readings=67141)
