import { useState, useRef, useEffect } from "react";
import { Sparkles, Send, RotateCcw, Square, ChevronDown } from "lucide-react";
import { day } from "./pulse";
import "./chat.css";
const url =
  (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "") +
  "/api/v1/agent/stream";
const tools = {
  reading: "Lecturas del CSV",
  summary: "Indicadores",
  quality: "Cobertura",
  compare: "Comparación",
  incidents: "Incidentes",
  query: "CSV",
  navigate: "Filtros",
  reset: "Restablecer",
  calendar: "Horarios comunes",
};
function read() {
  try {
    return JSON.parse(sessionStorage.getItem("pulse.session.v2") || "[]");
  } catch {
    return [];
  }
}
function Text({ text }) {
  return text
    .split(/(\*\*[^*]+\*\*)/g)
    .map((v, i) => (i % 2 ? <b key={i}>{v.slice(2, -2)}</b> : v));
}
export default function PulseChat({ view, navigate }) {
  const [stage, progress] = useState("");
  const [open, show] = useState(false),
    [list, set] = useState(read),
    [msg, write] = useState(""),
    [busy, wait] = useState(false),
    [err, error] = useState("");
  const end = useRef(null),
    ctrl = useRef(null),
    input = useRef(null);
  useEffect(() => {
    try {
      sessionStorage.setItem(
        "pulse.session.v2",
        JSON.stringify(list.slice(-40)),
      );
    } catch {}
  }, [list]);
  useEffect(() => {
    if (open) {
      end.current?.scrollIntoView({ block: "nearest" });
      if (!busy) input.current?.focus({ preventScroll: true });
    }
  }, [busy, open, list, err]);
  async function send(e) {
    e.preventDefault();
    const message = msg.trim();
    if (!message || busy) return;
    const req = new AbortController();
    ctrl.current = req;
    const timer = setTimeout(() => req.abort(), 135000);
    error("");
    progress("Conectando…");
    wait(true);
    write("");
    const history = list
      .slice(-16)
      .map(({ role, content }) => ({ role, content }));
    const current = [...list, { role: "user", content: message }];
    set(current);
    try {
      const res = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message, history, view }),
        signal: req.signal,
      });
      if (!res.ok) {
        const info = await res.json().catch(() => ({}));
        throw Error(
          typeof info.detail === "string"
            ? info.detail
            : "Error HTTP " +
                res.status +
                ". Verifica que hayas actualizado FastAPI.",
        );
      }
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let body,
        buffer = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop();
        for (const line of lines) {
          if (!line.trim()) continue;
          const event = JSON.parse(line);
          if (event.error) throw Error(event.error);
          if (event.step) progress(event.step);
          if (event.result) body = event.result;
        }
      }
      if (!body)
        throw Error(
          "La conexión terminó antes de recibir una respuesta verificada.",
        );
      if (body.action) navigate(body.action, body.reset);
      set([
        ...current,
        {
          role: "assistant",
          content: body.answer,
          source: body.provider,
          applied: body.action?.page || false,
          model: body.model,
          reviewModel: body.review_model,
          tools: body.tools,
          verification: body.verification,
          reviewer: body.reviewer,
        },
      ]);
    } catch (e) {
      set(list);
      write(message);
      error(
        req.signal.aborted
          ? "Consulta interrumpida."
          : e instanceof TypeError
            ? "No se pudo conectar al backend."
            : e.message,
      );
    } finally {
      clearTimeout(timer);
      wait(false);
    }
  }
  const d =
    view.page === "comparar"
      ? [view.first, view.second]
      : [view.start, view.end];
  if (!open)
    return (
      <button className="aiLaunch" onClick={() => show(true)}>
        <Sparkles /> Pulse IA
      </button>
    );
  return (
    <aside
      className="pulseChat"
      aria-label="Pulse IA"
      onKeyDown={(e) => {
        if (e.key === "Escape") show(false);
      }}
    >
      <div className="aiHead">
        <Sparkles />
        <b>Pulse IA</b>
        <button
          disabled={busy}
          title="Nueva conversación"
          onClick={() => {
            set([]);
            error("");
            write("");
          }}
        >
          <RotateCcw />
        </button>
        <button title="Minimizar chat" onClick={() => show(false)}>
          <ChevronDown />
        </button>
      </div>
      <div className="aiContext">
        <button
          disabled={busy}
          style={{ float: "right", color: "#ab3415", fontSize: 12 }}
          title="Restablecer panel"
          onClick={() => navigate(null, true)}
        >
          Restablecer
        </button>
        {view.page} · {day(d[0])} – {day(d[1])} · {view.from_hour}–
        {view.to_hour} h {view.severity !== "all" ? " · " + view.severity : ""}
      </div>
      <div className="aiLog" aria-live="polite">
        {!list.length && (
          <div className="aiIntro">
            <Sparkles />
            <h2>¿Qué quieres investigar?</h2>
            <p>
              Puedo consultar el CSV, explicar lo que ves o cambiar los filtros.
              También podemos conversar de otros temas.
            </p>
            <small>
              DeepSeek · Gemini como respaldo. Evita compartir datos sensibles.
            </small>
          </div>
        )}
        {list.map((m, i) => (
          <div key={i} className={"aiMsg " + m.role}>
            <Text text={m.content} />
            {m.source && (
              <small>
                {m.model ||
                  (m.source === "local"
                    ? "Pulse"
                    : m.source === "deepseek"
                      ? "DeepSeek"
                      : "Gemini")}
                {m.verification === "csv"
                  ? " · Cálculo local"
                  : m.verification === "review"
                    ? " · Revisión de " +
                      (m.reviewModel ||
                        (m.reviewer === "gemini" ? "Gemini" : "DeepSeek"))
                    : ""}
                {[...new Set(m.tools)].map((t) => " · " + tools[t])}
                {m.applied
                  ? " · Vista aplicada · " + m.applied
                  : m.applied === false
                    ? " · Panel sin cambios"
                    : ""}
              </small>
            )}
          </div>
        ))}
        {busy && <p role="status">{stage}</p>}
        {err && <p role="alert">{err}</p>}
        <div ref={end} />
      </div>
      <form onSubmit={send}>
        <textarea
          ref={input}
          rows={2}
          value={msg}
          maxLength={1800}
          disabled={busy}
          placeholder="Escribe una pregunta…"
          onChange={(e) => write(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing)
              send(e);
          }}
        />
        {busy ? (
          <button
            type="button"
            title="Detener"
            onClick={() => ctrl.current?.abort()}
          >
            <Square />
          </button>
        ) : (
          <button type="submit" title="Enviar" disabled={!msg.trim()}>
            <Send />
          </button>
        )}
      </form>
    </aside>
  );
}
