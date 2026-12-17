"""Resúmenes reproducibles para calidad y comparaciones por grupos de días."""
from functools import lru_cache
from datetime import date
import numpy as np
from services import analytics_service as s


def quality(report):
    q=report["quality"]
    longest=max(q["gaps"],key=lambda row:row["seconds"],default=None)
    if longest:
        h,rest=divmod(longest["seconds"],3600)
        m,sec=divmod(rest,60)
        longest={**longest,"duration":f"{h} h {m} min {sec} s"}
    return {**{k:q[k] for k in ("gap_count","missing","expected_records","coverage_pct")},"longest_gap":longest}


@lru_cache(maxsize=8)
def calendar_stats(start,end,lo,hi):
    """Promedios sobre los mismos segundos observados en TODAS las fechas seleccionadas."""
    days=[d for d in s.DATES if start<=d<=end]
    weekend=np.array([date.fromisoformat(d).weekday()>=5 for d in days])
    data=np.full((len(days),8640),np.nan)
    for i,d in enumerate(days):
        mask=s.select(d,d,lo,hi)
        data[i,s.SLOT[mask]]=s.X[mask]
    shared=np.isfinite(data).all(axis=0)
    out=dict(sat_sun=[d for i,d in enumerate(days) if weekend[i]],
             mon_fri=[d for i,d in enumerate(days) if not weekend[i]],
             common_slots_per_day=int(shared.sum()),period=[start,end,lo,hi])
    if not (weekend.any() and (~weekend).any() and shared.any()):
        return {**out,"comparison":None}
    def stats(mask):
        a=float(data[~weekend][:,mask].mean())
        b=float(data[weekend][:,mask].mean())
        return dict(mon_fri_avg=round(a,2),sat_sun_avg=round(b,2),
                    change_pct=round(100*(b/a-1),3) if a else None)
    hours=np.arange(8640)//360
    out["comparison"]=stats(shared)
    out["hourly"]=[dict(hour=h,slots=int((shared&(hours==h)).sum()),**stats(shared&(hours==h)))
                   for h in range(lo,hi+1) if (shared&(hours==h)).any()]
    return out


@lru_cache(maxsize=1)
def incident_days():
    report=s.report(s.DATES[0],s.DATES[-1],0,23)
    days={d:dict(starts=0,critical=0,seconds=0) for d in s.DATES}
    for event in report["anomalies"]:
        row=days[event["start"][:10]]
        row["starts"]+=1
        row["critical"]+=int(event["severity"]=="critical")
        row["seconds"]+=event["observed_seconds"]
    return days
