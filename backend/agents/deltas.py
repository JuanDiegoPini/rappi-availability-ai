"""Vuelve a buscar las dos lecturas en la serie original. No usa cifras escritas por el modelo."""
import re
from datetime import datetime
from agents.evidence import lookup, moment, dates, plain, fmt


def resolve_pair(turn):
    text=plain(turn.message)
    if not re.search(r"aument|variaci|diferencia|cambi|porcent|compar|subi|baj|disminu|creci|caida|delta|redujo",text):
        return None
    points=[]
    last=None
    for item in turn.history:
        if item.role!="user":
            continue
        msg=plain(item.content)
        point=moment(msg,turn.view,last)
        if point:
            points.append(point)
            last=point
        elif dates(msg) or re.search(r"\d+:\d+|cambiando de tema|otro tema",msg):
            points=[]
            last=None
    clocks=re.findall(r"\b(?:[01]?\d|2[0-3]):[0-5]\d:[0-5]\d\b",text)
    ds=dates(text)
    if len(clocks)==2 and len(ds)<=2:
        if not ds:
            if turn.view.start==turn.view.end:ds=[turn.view.start]
            elif last:ds=[last.date().isoformat()]
            else:return None
        try:
            points=[datetime.strptime(d+' '+t,'%Y-%m-%d %H:%M:%S') for d,t in zip([ds[0],ds[-1]],clocks)]
        except ValueError:
            return None
    elif ds or clocks:
        return None
    elif not re.search(r"(?:esas|estas|ambas|las dos|dos |ultimas|anteriores|entre ellas|entre los dos|entre ambos|respecto a la anterior)|^\W*(?:y )?(?:en que porcentaje|cuanto (?:aumento|subio|bajo|cambio|disminuyo|vario))",text):
        return None
    if len(points)<2 or re.search(r"\bdias?\b|promedios?|hora pico|semana|incidente|vs ayer|filtro|dashboard",text):
        return None
    a,b=map(lookup,points[-2:])
    x,y=a["visibility"],b["visibility"]
    delta=y-x if None not in (x,y) else None
    return dict(first=a,second=b,delta=delta,percent=100*delta/x if x and delta is not None else None)


def explain(pair):
    a,b=pair["first"],pair["second"]
    def describe(r):
        return r["timestamp"][:10]+" "+r["timestamp"][11:19]+" · "+fmt(r["visibility"])
    details=describe(a)+"\n"+describe(b)
    diff=pair["delta"]
    if diff is None:
        return "Falta al menos una lectura. No se puede calcular el cambio.\n\n"+details
    sign="+" if diff>0 else "−" if diff<0 else ""
    pct=pair["percent"]
    relative=("porcentaje indefinido porque la primera lectura fue cero" if pct is None
              else sign+format(abs(pct),".3f").replace(".",",")+" %")
    return f"Cambio de visibilidad: **{sign}{fmt(abs(diff))}** ({relative}).\n\n"+details
