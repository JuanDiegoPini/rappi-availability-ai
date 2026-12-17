"""Resolución de referencias temporales y evidencia numérica de la sesión."""
import re
import unicodedata
from datetime import datetime, timedelta
from functools import lru_cache
from agents.analysis_tools import s, View, Query, execute, update


def plain(text):
    return "".join(c for c in unicodedata.normalize("NFD",text.lower()) if not unicodedata.combining(c))


def dates(text):
    result=[]
    for m in re.finditer(r"\b(20\d\d-\d\d-\d\d)\b|\b(\d{1,2})\s+(?:de\s+)?feb(?:rero)?\b(?:\s+(?:de\s+)?(20\d\d))?",text):
        result.append(m[1] or f"{m[3] or '2026'}-02-{int(m[2]):02d}")
    return result


def moment(text,view,last=None):
    ds=dates(text)
    clocks=re.findall(r"\b([01]?\d|2[0-3]):([0-5]\d):([0-5]\d)\b",text)
    if len(clocks)==1 and len(ds)<=1:
        d=ds[0] if ds else view.start if view.start==view.end else (last.date().isoformat() if last else None)
        if d not in s.DATES:return None
        h,m,z=map(int,clocks[0])
        if re.search(r"\bp\.?\s*m\b",text) and h<12:h+=12
        return datetime.fromisoformat(d).replace(hour=h,minute=m,second=z)
    if last and not clocks and not ds:
        m=re.search(r"\b(\d{1,5}|diez|veinte|treinta|un|una)\s*(segundos?|minutos?|horas?|s)\s+(despues|mas tarde|antes)\b",text)
        if m:
            n={"diez":10,"veinte":20,"treinta":30,"un":1,"una":1}.get(m[1],m[1])
            return last+timedelta(seconds=int(n)*{"s":1,"m":60,"h":3600}[m[2][0]]*(-1 if m[3]=="antes" else 1))
    return None


def lookup(t):
    key=t.isoformat()+"-05:00"
    x=s.SERIES.get(key,float("nan"))
    return {"timestamp":key,"visibility":int(x) if x==x else None}


def comparison(v):
    r=s.compare(v.first,v.second,v.from_hour,v.to_hour)
    r.pop("hourly")
    r["individual_days"]={d:s.report(d,d,v.from_hour,v.to_hour)["summary"] for d in (v.first,v.second)}
    return r


@lru_cache(maxsize=1)
def overview():
    days={}
    for d in s.DATES:
        rep=s.report(d,d,0,23)
        events=rep["anomalies"]
        days[d]=dict(events=len(events),critical=sum(e["severity"]=="critical" for e in events),
                     seconds=sum(e["selected_seconds"] for e in events),
                     coverage=rep["summary"]["coverage_pct"])
    return days


def prepare(turn):
    view=turn.view
    text=plain(turn.message)
    context={"screen":view.model_dump(),"range":[s.DATES[0],s.DATES[-1]]}
    trace=[]
    action=None
    last=None
    for item in turn.history:
        if item.role=="user":
            last=moment(plain(item.content),view,last) or last
    t=moment(text,view,last)
    if t:
        context["reading"]=lookup(t)
        trace.append("query")
    if re.search(r"\bcompar\w*|\bvs\b|\bfrente a\b",text):
        ds=dates(text)
        if len(ds)==1:
            pair=re.search(r"\b(\d{1,2})\s+(?:con|y|vs\.?|contra|frente a)\s+(?:el )?(\d{1,2})\s+(?:de )?feb",text)
            if pair:ds=[f"2026-02-{int(day):02d}" for day in pair.groups()]
        base=ds[0] if len(ds)==1 else view.start if view.start==view.end else None
        if base in s.DATES and re.search(r"dia (?:anterior|previo)|\banterior\b|\bvispera\b",text):
            ds=[(datetime.fromisoformat(base)-timedelta(days=1)).date().isoformat(),base]
        if len(ds)==2 and all(d in s.DATES for d in ds) and not t:
            action=update(view,dict(page="comparar",first=ds[0],second=ds[1]))
            trace.extend(["compare","navigate"])
    if action or view.page=="comparar":
        context["comparison"]=comparison(action or view)
    elif not t:
        context["kpi"]=s.report(*view.args())["summary"]
    if re.search(r"investig|prioriz|gerente|peor dia|mas problemas|operacion|diagnostic",text):
        context["all_days"]=overview()
        trace.append("incidents")
    return context,action,trace


def validated(raw,view):
    if not isinstance(raw,dict):raise ValueError()
    raw=raw.copy()
    values=raw.pop("arguments",{})
    if not isinstance(values,dict):raise ValueError()
    raw={**values,**raw}
    filters=raw.get("filters") or {}
    if not isinstance(filters,dict):raise ValueError()
    filters=filters.copy()
    for k in list(filters):
        if k in Query.model_fields and k not in ("tool","filters"):
            raw[k]=filters.pop(k)
    for k in list(raw):
        if k in View.model_fields:
            filters[k]=raw.pop(k)
    for k in ("date","day"):
        d=raw.pop(k,None) or filters.pop(k,None)
        if d:filters.update(start=d,end=d)
    clock=raw.pop("time",None) or filters.pop("time",None)
    if clock:raw.update(time_start=clock,time_end=clock,group="reading")
    if raw.get("tool")=="summary":
        if "start" in filters and "end" not in filters:filters["end"]=filters["start"]
        if "end" in filters and "start" not in filters:filters["start"]=filters["end"]
    raw["filters"]=filters
    q=Query.model_validate(raw)
    v=update(view,filters)
    result,nav=execute(q,view)
    if q.tool=="compare":
        result["individual_days"]=comparison(v)["individual_days"]
        nav=update(v,{"page":"comparar"})
    return q,dict(applied=v.model_dump(),data=result),nav


def fmt(x):
    if x is None:return "sin medición"
    return f"{x:,.2f}".replace(",","_").replace(".",",").replace("_",".").removesuffix(",00")


