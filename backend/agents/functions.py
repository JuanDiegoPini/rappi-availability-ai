"""Contratos nativos y ejecución acotada. Ninguna función interpreta la pregunta."""
from datetime import datetime, timedelta, timezone
from agents.periods import calendar_stats
from agents.analysis_tools import s, Query, update, execute

def text(desc):
    return {"type":"string","description":desc}

def enum(*values):
    return {"type":"string","enum":list(values)}

def spec(name,desc,params,required=()):
    schema={"type":"object","properties":params}
    if required:schema["required"]=list(required)
    return {"type":"function","function":{"name":name,"description":desc,"parameters":schema}}

hour={"type":"integer","minimum":0,"maximum":23}
hours={"from_hour":hour,"to_hour":hour}
date=text("YYYY-MM-DD en el historial")
window={"start":date,"end":date,**hours,"scope":enum("screen","all")}
severity=enum("all","medium","high","critical")
order=enum("asc","desc","time")
limit={"type":"integer","minimum":1,"maximum":30}
tools=[
    spec("reset","Restablece TODOS los filtros y vuelve al resumen. Ejecuta esta acción si piden quitar filtros o volver al estado inicial.",{}),
    spec("calendar","Compara lunes a viernes con sábado y domingo en los segundos comunes de TODAS las fechas indicadas. scope all para el archivo completo.",window),
    spec("summary","Indicadores y cobertura. Un solo día: start=end. scope all reinicia filtros.",window),
    spec("quality","Mediciones, intervalos sin datos y consolidación completa.",window),
    spec("incidents","Incidentes, gravedad y resumen diario. Para todo el historial usa scope all.",
         {**window,"severity":severity,"sort":enum("duration","drop","start"),"order":order,"limit":limit}),
    spec("reading","Lee un instante. Con second o offset_seconds calcula cambio absoluto y porcentual entre dos lecturas.",
         {"first":text("YYYY-MM-DD HH:MM:SS Bogotá"),"second":text("YYYY-MM-DD HH:MM:SS Bogotá"),
          "offset_seconds":{"type":"integer","minimum":-31536000,"maximum":31536000}},["first"]),
    spec("compare","Compara promedios en momentos comunes. Abre Comparar salvo show=false.",
         {"first":date,"second":date,**hours,"show":{"type":"boolean"}},["first","second"]),
    spec("navigate","Aplica filtros al panel. Para abrir un día usa start=end. scope all restablece.",
         {**window,"page":enum("resumen","calidad","incidentes"),"severity":severity,
          "interval":enum(*s.BUCKETS)}),
    spec("query","Consulta flexible. matched_pct es el porcentaje que cumple los límites inclusivos. group reading devuelve lecturas individuales, el resto devuelve [grupo,valor,n].",
         {**window,"field":enum("visibility","expected","gap_seconds","change_pct","deviation_pct"),
          "group":enum("all","day","hour","day_hour","weekday","minute","reading"),
          "metric":enum("mean","count","min","max","sum","median","std","percentile"),
          "percentile":{"type":"number"},"order":order,"limit":limit,
          "weekdays":{"type":"array","items":{"type":"integer"},"description":"0 lunes a 6 domingo"},
          "time_start":text("HH:MM:SS"),"time_end":text("HH:MM:SS"),
          "min_value":{"type":"number"},"max_value":{"type":"number"}}),
]
schemas={item["function"]["name"]:item["function"]["parameters"] for item in tools}


def parse_time(value):
    t=datetime.fromisoformat(value)
    if t.tzinfo:t=t.astimezone(timezone(timedelta(hours=-5))).replace(tzinfo=None)
    if t.date().isoformat() not in s.DATES:raise ValueError("Fecha fuera del historial")
    return t


def sample(t):
    key=t.isoformat()+"-05:00"
    x=s.SERIES.get(key,float("nan"))
    return {"timestamp":key,"visibility":None if x!=x else int(x)}


def readings(args):
    t=parse_time(args["first"])
    a=sample(t)
    if len(args)==1:return a
    if len(args)>2:raise ValueError("Elige second u offset_seconds")
    other=parse_time(args["second"]) if "second" in args else t+timedelta(seconds=int(args["offset_seconds"]))
    b=sample(other)
    x,y=a["visibility"],b["visibility"]
    diff=None if None in (x,y) else y-x
    return dict(first=a,second=b,delta=diff,change_pct=round(100*diff/x,6) if x and diff is not None else None)


def run(name,args,view):
    schema=schemas.get(name)
    if not schema or not isinstance(args,dict):raise ValueError("Herramienta o argumentos inválidos")
    args={k:v for k,v in args.items() if v is not None}
    if args.keys()-schema["properties"].keys() or set(schema.get("required",[]))-args.keys():
        raise ValueError("Faltan campos o hay argumentos desconocidos")
    if name=="reset":
        v=type(view)()
        return v.model_dump(),v
    if name=="reading":return readings(args),None
    if name=="compare":
        show=args.pop("show",True)
        v=update(view,{**args,"page":"comparar"})
        out=s.compare(v.first,v.second,v.from_hour,v.to_hour)
        out["individual_days"]={d:s.report(d,d,v.from_hour,v.to_hour)["summary"] for d in (v.first,v.second)}
        return out,v if show else None
    if args.pop("scope","screen")=="all":
        view=type(view)()
    params={k:args.pop(k) for k in list(args) if k in type(view).model_fields}
    if "start" in params and "end" not in params:params["end"]=params["start"]
    if name=="navigate":params.setdefault("page","resumen")
    v=update(view,params)
    if name=="calendar":return calendar_stats(*v.args()),None
    if name=="navigate":return v.model_dump(),v
    if name=="incidents":args.setdefault("limit",5)
    data,_=execute(Query(tool=name,**args),v)
    if name=="incidents":
        daily={}
        for d in s.DATES:
            if not v.start<=d<=v.end:continue
            items=s.report(d,d,v.from_hour,v.to_hour)["anomalies"]
            days=[e for e in items if v.severity=="all" or e["severity"]==v.severity]
            daily[d]=dict(total=len(days),seconds=sum(e["selected_seconds"] for e in days),
                          critical=sum(e["severity"]=="critical" for e in days))
        data["daily"]=daily
    return {"period":v.args(),"data":data},None
