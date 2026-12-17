"""Consultas de sólo lectura sobre las mismas series que usa FastAPI."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
import numpy as np
from services import analytics_service as s


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Window(Strict):
    start: str = s.DATES[0]
    end: str = s.DATES[-1]
    from_hour: int = Field(0, ge=0, le=23)
    to_hour: int = Field(23, ge=0, le=23)

    @model_validator(mode="after")
    def valid_window(self):
        if self.start not in s.DATES or self.end not in s.DATES or self.start > self.end or self.from_hour > self.to_hour:
            raise ValueError("Rango fuera del historial o invertido")
        return self

    def args(self):
        return self.start, self.end, self.from_hour, self.to_hour


class View(Window):
    page: Literal["resumen","incidentes","comparar","calidad"] = "resumen"
    interval: Literal["10s","1min","5min","15min","1h","1d"] = "15min"
    severity: Literal["all","critical","high","medium"] = "all"
    first: str = s.DATES[0]
    second: str = s.DATES[-1]

    @model_validator(mode="after")
    def valid_dates(self):
        if self.first not in s.DATES or self.second not in s.DATES:
            raise ValueError("Fechas de comparación inválidas")
        if self.start != self.end and self.interval == "10s":
            self.interval = "1min"
        return self


class Query(Strict):
    tool: Literal["summary","quality","incidents","compare","query","navigate"]
    filters: dict = Field(default_factory=dict)
    group: Literal["all","day","hour","day_hour","weekday","minute","reading"] = "all"
    metric: Literal["mean","min","max","sum","count","median","std","percentile"] = "mean"
    field: Literal["visibility","expected","change_pct","gap_seconds","deviation_pct"] = "visibility"
    order: Literal["asc","desc","time"] = "desc"
    sort: Literal["duration","drop","start"] = "duration"
    limit: int = Field(12,ge=1,le=30)
    percentile: float = Field(95,ge=0,le=100)
    min_value: float | None = None
    max_value: float | None = None
    weekdays: list[int] = Field(default_factory=list,max_length=7)
    time_start: str = Field("00:00:00",pattern=r"^([01]\d|2[0-3]):[0-5]\d:[0-5]\d$")
    time_end: str = Field("23:59:59",pattern=r"^([01]\d|2[0-3]):[0-5]\d:[0-5]\d$")


def update(view, values):
    params = view.model_dump()
    if values.get("page") != "incidentes" and "page" in values:
        params["severity"] = "all"
    return View.model_validate({**params, **values})


def percentage(a, b):
    out = np.full(len(a),np.nan)
    np.divide((a-b)*100,b,out=out,where=b>0)
    return out


previous = np.roll(s.X,1)
previous[0] = np.nan
ids = np.flatnonzero(s.VALID)
gaps = np.full_like(s.X,np.nan)
gaps[ids] = np.diff(ids,prepend=ids[0]-1)*10-10
FIELDS = {"visibility":s.X, "expected":s.REF, "gap_seconds":gaps,
          "change_pct":percentage(s.X,previous), "deviation_pct":percentage(s.X,s.REF)}
CLOCK = s.T.strftime("%H:%M:%S").to_numpy()
GROUPS = {"day":s.DAY, "hour":s.HOUR, "day_hour":s.T.strftime("%Y-%m-%d %H").to_numpy(),
          "weekday":s.T.dayofweek.to_numpy(), "minute":s.T.strftime("%Y-%m-%d %H:%M").to_numpy()}


def aggregate(q,v):
    import pandas as pd
    values = FIELDS[q.field]
    mask = s.select(*v.args()) & s.VALID & np.isfinite(values)
    mask &= (CLOCK>=q.time_start) & (CLOCK<=q.time_end)
    if q.time_start>q.time_end or any(not 0<=i<=6 for i in q.weekdays):raise ValueError("Revisa horas o días")
    if q.weekdays:
        mask &= np.isin(GROUPS["weekday"],q.weekdays)
    denominator=int(mask.sum())
    if q.min_value is not None:
        mask &= values>=q.min_value
    if q.max_value is not None:
        mask &= values<=q.max_value
    idx = np.flatnonzero(mask)
    result = dict(eligible=denominator,matched_pct=round(100*len(idx)/denominator,5) if denominator else None,matched=int(len(idx)),field=q.field,metric=q.metric,group=q.group)
    if not len(idx):
        return {**result,"rows":[]}
    if q.group=="reading":
        if q.order!="time":
            idx=idx[np.argsort(values[idx] if q.order=="asc" else -values[idx],kind="stable")]
        return {**result,"rows":[[s.stamp(i),round(float(values[i]),5)] for i in idx[:q.limit]]}
    key=GROUPS[q.group][idx] if q.group!="all" else np.zeros(len(idx),dtype=int)
    grouped=pd.Series(values[idx]).groupby(key)
    if q.metric=="percentile":
        out=grouped.quantile(q.percentile/100)
    elif q.metric=="std":
        out=grouped.std(ddof=0)
    else:
        out=grouped.agg(q.metric)
    if q.order!="time":
        out=out.sort_values(ascending=q.order=="asc",kind="stable")
    counts=grouped.size()
    return {**result,"groups":len(out),"rows":[["total" if q.group=="all" else str(k),round(float(n),5),int(counts[k])] for k,n in out.head(q.limit).items()]}


def execute(q,view):
    v=update(view,q.filters)
    if q.tool=="navigate":
        return v.model_dump(),v
    if q.tool=="query":
        return aggregate(q,v),None
    if q.tool=="compare":
        return s.compare(v.first,v.second,v.from_hour,v.to_hour),None
    report=s.report(*v.args())
    if q.tool=="incidents":
        rows=[e for e in report["anomalies"] if v.severity=="all" or e["severity"]==v.severity]
        key={"duration":"observed_seconds","drop":"max_drop_pct","start":"start"}[q.sort]
        rows.sort(key=lambda e:e[key],reverse=q.order=="desc")
        return dict(total=len(rows),items=[{k:e[k] for k in ("start","observed_seconds","max_drop_pct","severity","worst_at","actual","expected","recovered_at")} for e in rows[:q.limit]]),None
    return report[q.tool],None
