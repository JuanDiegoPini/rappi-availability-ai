import { useEffect, useState } from "react";
const base =
  (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "") +
  "/api/v1/dashboard";
export function useData(path) {
  const [state, set] = useState({});
  const [attempt, retry] = useState(0);
  useEffect(() => {
    if (path == null) return;
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort("timeout"), 25000);
    fetch(base + path, { signal: ctrl.signal })
      .then(async (res) => {
        const json = await res.json();
        if (!res.ok)
          throw new Error(
            typeof json.detail === "string"
              ? json.detail
              : "Revisa los filtros del panel.",
          );
        if (!ctrl.signal.aborted) set({ path, attempt, data: json });
      })
      .catch((err) => {
        if (ctrl.signal.aborted && ctrl.signal.reason !== "timeout") return;
        set({
          path,
          attempt,
          error:
            err instanceof TypeError || ctrl.signal.aborted
              ? "No pudimos conectar con FastAPI. Verifica el servidor y el origen permitido."
              : err.message,
        });
      })
      .finally(() => clearTimeout(timer));
    return () => {
      clearTimeout(timer);
      ctrl.abort();
    };
  }, [path, attempt]);
  return {
    ...(state.path === path && attempt === state.attempt ? state : {}),
    retry: () => retry((n) => n + 1),
  };
}
export const num = (n, p = 0) =>
  n == null
    ? "Sin datos"
    : n.toLocaleString("es-CO", { maximumFractionDigits: p });
export const pct = (n) => (n == null ? "Sin datos" : num(n, 2) + " %");
export const pad = (n) => String(n).padStart(2, "0");
export const hour = (h) => pad(h) + ":00";
export const day = (d) =>
  d
    ? Number(d.slice(8, 10)) +
      " " +
      [
        "ene",
        "feb",
        "mar",
        "abr",
        "may",
        "jun",
        "jul",
        "ago",
        "sep",
        "oct",
        "nov",
        "dic",
      ][Number(d.slice(5, 7)) - 1]
    : "—";
export const when = (t) => (t ? day(t) + " · " + t.slice(11, 19) : "Sin datos");
export const duration = (s) =>
  s == null
    ? "Sin datos"
    : (s >= 3600 ? Math.floor(s / 3600) + " h " : "") +
      Math.floor((s % 3600) / 60) +
      " min " +
      Math.floor(s % 60) +
      " s";
export const intervals = {
  "10s": "10 segundos",
  "1min": "1 minuto",
  "5min": "5 minutos",
  "15min": "15 minutos",
  "1h": "1 hora",
  "1d": "1 día",
};
export const hours = Array.from({ length: 24 }, (_, i) => i);
export function download(rows, name) {
  if (!rows?.length) return;
  const cell = (v) => '"' + String(v ?? "").replaceAll('"', '""') + '"';
  const csv = [Object.keys(rows[0]), ...rows.map(Object.values)]
    .map((r) => r.map(cell).join(";"))
    .join("\r\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob(["\ufeff" + csv], { type: "text/csv;charset=utf-8" }),
  );
  a.download = "Pulse-" + name + ".csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
