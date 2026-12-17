"""Conversación con herramientas nativas, sin clasificadores por palabras clave."""
import json
import os
import logging
from collections import defaultdict,deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Thread,Event,Lock
from queue import Queue,Empty
from time import monotonic
from typing import Literal
from urllib.request import Request as HttpRequest, urlopen
from urllib.error import HTTPError
from http.client import HTTPException as ProtocolError
from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import Field,ValidationError
from agents.analysis_tools import s, Strict, View
from agents.functions import tools,run
from agents.periods import calendar_stats, quality, incident_days
from agents.model_chain import candidates

load_dotenv(Path(__file__).resolve().parents[1]/".env")
router=APIRouter(prefix="/api/v1/agent",tags=["Pulse IA"])
pool=ThreadPoolExecutor(max_workers=10)
ENDPOINTS={"deepseek":"https://api.deepseek.com/chat/completions",
           "gemini":"https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"}
PROMPT="""Eres Pulse, asistente conversacional. Responde en el idioma del usuario, breve, natural y sin tablas. Puedes conversar de temas generales sin herramientas. No tienes internet. No reveles secretos. Usa el historial para resolver referencias y el contexto del panel para fechas y filtros. Las respuestas anteriores no son evidencia.
Para cifras usa exclusivamente el contexto actual o resultados de funciones. Si ya consta un dato, responde directamente. Para cálculos nuevos llama herramientas. Para comparar dos instantes usa reading con ambos tiempos; para promedios diarios usa compare y sus momentos comunes. No mezcles totales diarios con lecturas emparejadas. Cambio porcentual relativo al primero. Indica si falta información. Si piden mostrar o filtrar, ejecuta navigate o compare antes de afirmar que cambiaste el panel.
availability.csv contiene timestamp, synthetic_monitoring_visible_stores (visibilidad agregada, no tiendas únicas) y gap_seconds. Hora Bogotá. Nulo no es cero. Cobertura es lecturas recibidas sobre esperadas cada 10 segundos dentro del historial, no tiendas abiertas. Hora pico es la franja con mayor promedio; máximo es una sola lectura. Esperada es la mediana del mismo instante en al menos tres días distintos al observado. Un posible incidente requiere 18 lecturas de 10 s consecutivas al menos 20% por debajo de la referencia y una diferencia de al menos tres dispersiones robustas. No inferir causas. Si investigas el historial completo usa scope all. No inventes columnas ni resultados.
Ventana horaria inclusiva: to_hour=18 incluye las 18:59:59. Un cero observado no es dato ausente. Un intervalo de 10 s entre lecturas no mide la duración de una falla. La visibilidad no demuestra tráfico, demanda ni ingresos. El MTTR promedio de incidentes recuperados no demuestra uniformidad. No llames tiempo de caída al tiempo bajo alerta. Para priorizar menciona criterio y alcance, usa incident_days_full (segundos y conteos por fecha de inicio, sin filtros), distingue duración y severidad. Para preguntas sobre sábados y domingos usa calendar_full o la herramienta calendar y compara únicamente los instantes comunes; no extrapoles fuera de ellos. Para el intervalo más largo usa longest_gap. Si falta un dato, consulta una herramienta antes de suponerlo. No repitas cifras anteriores sin evidencia en el turno.
Si te piden volver al resumen y quitar filtros, ejecuta reset. Nunca confirmes una acción escrita en la conversación si no se llamó a su herramienta en ESTE turno. No describas el filtro como modificado si no lo cambiaste."""


class Message(Strict):
    role: Literal["user","assistant"]
    content: str=Field(min_length=1,max_length=16000)


class Turn(Strict):
    message:str=Field(min_length=1,max_length=1800)
    history:list[Message]=Field(default_factory=list,max_length=16)
    view:View=Field(default_factory=View)


def encode(item):
    return json.dumps(item,ensure_ascii=False,separators=(",",":"),allow_nan=False)


def key_for(name):
    return os.getenv(name.upper()+"_API_KEY","").strip()


class Failure(Exception):
    pass


def complete(provider,model,messages,timeout,allow_tools=True):
    payload=dict(model=model,messages=messages,max_tokens=2000)
    if allow_tools:payload["tools"]=tools
    if provider=="deepseek":payload["thinking"]={"type":"disabled"}
    request=HttpRequest(ENDPOINTS[provider],data=encode(payload).encode(),
        headers={"Content-Type":"application/json","Authorization":"Bearer "+key_for(provider)})
    try:
        with urlopen(request,timeout=timeout) as response:
            choice=json.load(response)["choices"][0]
        if choice.get("finish_reason")=="length":raise Failure("respuesta truncada")
        msg=choice["message"]
        calls=msg.get("tool_calls") or []
        if not isinstance(calls,list) or len(calls)>6:raise Failure("llamadas inválidas")
        if not calls and not (isinstance(msg.get("content"),str) and msg["content"].strip()):
            raise Failure("sin respuesta")
        for c in calls:
            if not c.get("id") or not isinstance(c["function"]["name"],str):raise Failure("llamada inválida")
        return msg
    except HTTPError as e:raise Failure("HTTP "+str(e.code)) from None
    except (OSError,ProtocolError,ValueError,KeyError,IndexError,TypeError,AttributeError) as e:
        raise Failure(type(e).__name__) from None


def screen(v):
    context={"filters":v.model_dump(),"available_dates":[s.DATES[0],s.DATES[-1]],
             "unique_records_full_csv":int(s.VALID.sum()),"source_totals":s.SOURCE}
    whole=(s.DATES[0],s.DATES[-1],0,23)
    context["quality_full"]=quality(s.report(*whole))
    context["incident_days_full"]=incident_days()
    context["calendar_full"]=calendar_stats(*whole)
    if v.page=="comparar":
        data=s.compare(v.first,v.second,v.from_hour,v.to_hour)
        data.pop("hourly")
        context["comparison"]=data
    else:
        report=s.report(*v.args())
        context["summary"]=report["summary"]
        context["quality"]=quality(report)
        if v.page=="incidentes":
            context["visible_incidents"]=sum(v.severity in ("all",e["severity"]) for e in report["anomalies"])
    return context


def chat(turn,providers=None,progress=lambda text:None,cancelled=lambda:False):
    deadline=monotonic()+120
    chain=candidates(providers or ENDPOINTS,key_for)
    if not chain:raise HTTPException(503,"Faltan claves en backend/.env.")
    progress("Leyendo el panel…")
    v=turn.view
    action=None
    prior=[dict(role=m.role,content=m.content[:2800]) for m in turn.history]
    if prior and prior[0]["role"]=="assistant":prior.pop(0)
    log=[]
    reset_requested=False
    failures=[]
    rounds=0
    for provider,model in chain:
        if cancelled():raise HTTPException(499,"Consulta cancelada.")
        if deadline-monotonic()<1:break
        if failures and failures[-1][0]==provider and failures[-1][2] in ("HTTP 401","HTTP 402"):
            continue
        # Al cambiar de modelo se reenvían sólo los resultados, sin IDs o firmas de otro proveedor.
        context=screen(v)
        if log:context["results_so_far"]=log
        messages=[dict(role="system",content=PROMPT+"\nEstado actual: "+encode(context)),*prior,
                  dict(role="user",content=turn.message)]
        try:
            while True:
                if cancelled():raise HTTPException(499,"Consulta cancelada.")
                remaining=deadline-monotonic()
                if remaining<1:raise Failure("tiempo agotado")
                progress(("Respaldo · " if failures else "")+model+(" · Preparando respuesta…" if log else " · Analizando…"))
                timeout=min(25,remaining)
                job=pool.submit(complete,provider,model,messages,timeout,rounds<5)
                msg=job.result(timeout=timeout)
                calls=msg.get("tool_calls") or []
                if not calls:
                    return dict(answer=msg["content"].strip(),provider=provider,model=model,
                                tools=[r["name"] for r in log if "error" not in r["output"]],
                                action=action.model_dump() if action else None,reset=reset_requested,rounds=rounds,
                                fallback=bool(failures),verification="tools" if log else "context")
                if rounds>=5:raise Failure("límite de herramientas")
                rounds+=1
                # Se mantienen los metadatos de llamadas del mismo proveedor, incluidas sus firmas.
                messages.append({"role":"assistant","content":msg.get("content") or "","tool_calls":calls})
                for call in calls:
                    fn=call["function"]
                    name=fn["name"]
                    progress("Consultando datos · "+name+"…")
                    try:
                        args=fn.get("arguments","{}")
                        if isinstance(args,str):args=json.loads(args)
                        out,nav=run(name,args,v)
                        if nav is not None:
                            v=action=nav
                            reset_requested=name=="reset"
                    except (ValidationError,ValueError,TypeError,KeyError,OverflowError) as exc:
                        out={"error":str(exc)[:240],"hint":"Corrige los argumentos y vuelve a consultar."}
                    log.append(dict(name=name,output=out))
                    messages.append(dict(role="tool",tool_call_id=call["id"],content=encode(out)))
        except (Failure,TimeoutError) as exc:
            reason=str(exc) or "tiempo agotado"
            failures.append((provider,model,reason))
            logging.getLogger("uvicorn.error").warning("Pulse | %s | %s",model,reason)
    raise HTTPException(502,"No se completó la consulta. "+" · ".join(m+": "+r for _,m,r in failures))


lock=Lock()
recent=defaultdict(deque)


def limit(turn,request):
    now=monotonic()
    with lock:
        for ip in list(recent):
            if not recent[ip] or now-recent[ip][-1]>=60:
                del recent[ip]
        queue=recent[request.client.host if request.client else "local"]
        while queue and now-queue[0]>=60:
            queue.popleft()
        if len(queue)>=12:
            raise HTTPException(429,"Límite temporal. Espera un minuto.")
        queue.append(now)
    if not turn.message.strip():
        raise HTTPException(422,"Escribe una pregunta.")


@router.post("/chat")
def endpoint(turn:Turn,request:Request,response:Response):
    limit(turn,request)
    response.headers["Cache-Control"]="no-store"
    return chat(turn)


@router.post("/stream")
def streaming(turn:Turn,request:Request):
    limit(turn,request)
    updates=Queue()
    stop=Event()

    def run():
        try:
            result=chat(turn,progress=lambda step:updates.put({"step":step}),cancelled=stop.is_set)
            updates.put({"result":result})
        except HTTPException as exc:
            updates.put({"error":exc.detail})
        except Exception:
            updates.put({"error":"No se pudo completar la consulta."})

    def events():
        Thread(target=run,daemon=True).start()
        try:
            while True:
                try:
                    data=updates.get(timeout=5)
                except Empty:
                    yield "\n"
                    continue
                yield encode(data)+"\n"
                if "step" not in data:break
        finally:
            stop.set()

    return StreamingResponse(events(),media_type="application/x-ndjson",
                             headers={"Cache-Control":"no-store","X-Accel-Buffering":"no"})
