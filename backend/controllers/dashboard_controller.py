from datetime import date
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from services import analytics_service as svc

router = APIRouter(prefix="/api/v1/dashboard", tags=["Dashboard"])
Interval = Literal["10s","1min","5min","15min","1h","1d"]


def hours(from_hour: int = Query(0, ge=0, le=23), to_hour: int = Query(23, ge=0, le=23)):
    if from_hour > to_hour:
        raise HTTPException(422, "La hora inicial debe ser menor o igual a la final")
    return from_hour, to_hour


def check_day(day):
    if day not in svc.DATES:
        raise HTTPException(422, f"Fecha fuera de rango. Usa {svc.DATES[0]} a {svc.DATES[-1]}")
    return day


def filters(start: date | None = None, end: date | None = None, window=Depends(hours)):
    a = check_day(str(start or svc.DATES[0]))
    b = check_day(str(end or svc.DATES[-1]))
    if a > b:
        raise HTTPException(422, "La fecha inicial supera la final")
    return a, b, *window


def series(f, interval):
    mask = svc.select(*f)
    if interval == "10s" and mask.sum() > 10000:
        raise HTTPException(422, "Para ver cada 10 segundos selecciona un día o menos")
    return svc.timeline(mask, interval)


@router.get("/meta")
def metadata():
    """Rango y opciones para inicializar los filtros."""
    return dict(start=svc.stamp(0), end=svc.stamp(-1), dates=svc.DATES,
                timezone="America/Bogota", intervals=list(svc.BUCKETS), cadence_seconds=10,
                metric="synthetic_monitoring_visible_stores")


@router.get("")
def dashboard(interval: Interval = "15min", f=Depends(filters)):
    """Panel completo. Los extremos de fecha y hora son inclusivos."""
    return dict(**svc.report(*f), timeline=series(f, interval))


@router.get("/timeline")
def timeline(interval: Interval = "15min", f=Depends(filters)):
    """Serie observada y referencia histórica. Interrumpir la línea al cambiar segment."""
    return series(f, interval)


@router.get("/comparison")
def comparison(first: date, second: date, window=Depends(hours)):
    """Compara dos fechas sólo en segundos observados en ambas."""
    return svc.compare(check_day(str(first)), check_day(str(second)), *window)


def register_section(name, title):
    def section(f=Depends(filters)):
        return svc.report(*f)[name]
    router.add_api_route("/"+name, section, methods=["GET"], name=name, summary=title)


for key, title in {
    "summary":"Indicadores del periodo", "hourly":"Promedio por hora local",
    "daily":"Promedio por día", "heatmap":"Mapa de calor por día y hora",
    "anomalies":"Posibles incidentes sostenidos", "quality":"Cobertura e interrupciones"
}.items():
    register_section(key, title)
