import PulseChat from "./PulseChat";
import { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  LayoutDashboard,
  ShieldCheck,
  ArrowLeftRight,
  TriangleAlert,
  CalendarDays,
  SlidersHorizontal,
  ChevronDown,
  ArrowUpRight,
  Download,
  CircleHelp,
  Clock3,
  Eye,
  TrendingUp,
  TrendingDown,
  RotateCcw,
  X,
  ArrowRight,
  Activity,
  Timer,
  Database,
  ChevronRight,
} from "lucide-react";
import {
  useData,
  num,
  day,
  when,
  hour,
  hours,
  pct,
  duration,
  download,
} from "./pulse";
import { Timeline, Hours, Heat, Chart, Spark } from "./Charts";
import "./pulse.css";

const pages = ["Resumen", "Incidentes", "Comparar", "Calidad"];
const icons = [LayoutDashboard, TriangleAlert, ArrowLeftRight, ShieldCheck];
const titles = [
  "Visibilidad de tiendas",
  "Centro de incidentes",
  "Comparar fechas",
  "Calidad de datos",
];
const level = { critical: "Crítica", high: "Alta", medium: "Media" };
const defaults = (m) => ({
  start: m.dates[0],
  end: m.dates.at(-1),
  from_hour: 0,
  to_hour: 23,
});
function Message({ request }) {
  return (
    <div className="box empty" role="status">
      {request.error ? (
        <>
          <TriangleAlert />
          {request.error}
          <button className="action" onClick={request.retry}>
            Reintentar
          </button>
        </>
      ) : (
        <>
          <i className="spin" />
          Cargando mediciones…
        </>
      )}
    </div>
  );
}
function Dialog({ title, close, children }) {
  const ref = useRef();
  useEffect(() => {
    ref.current.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={close}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <div className="inside">
        <div className="row">
          <h2>{title}</h2>
          <button className="icon" aria-label="Cerrar" onClick={close}>
            <X />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}
function Filters({ meta, f, apply, close }) {
  const [v, set] = useState(f);
  const bad = v.start > v.end || v.from_hour > v.to_hour;
  return (
    <Dialog title="Filtrar mediciones" close={close}>
      <p>Hora de Bogotá (UTC−5). Se incluye la última hora completa.</p>
      <div className="form">
        {["start", "end", "from_hour", "to_hour"].map((k, i) => (
          <label key={k}>
            {["Fecha inicial", "Fecha final", "Hora inicial", "Hora final"][i]}
            <select
              value={v[k]}
              onChange={(e) =>
                set({ ...v, [k]: i < 2 ? e.target.value : +e.target.value })
              }
            >
              {(i < 2 ? meta.dates : hours).map((item) => (
                <option key={item} value={item}>
                  {i < 2 ? day(item) + " " + item.slice(0, 4) : hour(item)}
                </option>
              ))}
            </select>
          </label>
        ))}
      </div>
      {bad && <p role="alert">Revisa el orden de fechas y horas.</p>}
      <div className="row">
        <button onClick={() => set(defaults(meta))}>Restablecer</button>
        <button className="action" disabled={bad} onClick={() => apply(v)}>
          Aplicar filtros
        </button>
      </div>
    </Dialog>
  );
}
function Stats({ items }) {
  return (
    <div className="cards">
      {items.map(([Icon, title, value, sub, arr], i) => (
        <section className={"box stat s" + i} key={title}>
          <div className="statTitle">
            <i>
              <Icon />
            </i>
            {title}
          </div>
          <div className="number">{value}</div>
          <small>{sub}</small>
          {arr && <Spark arr={arr} />}
        </section>
      ))}
    </div>
  );
}
function Overview({ r, f, apply, go, interval, change, detail }) {
  const s = r.summary,
    q = r.quality;
  const daily = r.daily.map((a) => a.average),
    hrs = r.hourly.map((a) => a.average);
  return (
    <>
      <Stats
        items={[
          [
            Eye,
            "Visibilidad promedio",
            num(s.average),
            num(s.records) + " mediciones",
            daily,
          ],
          [
            TrendingUp,
            "Máxima visibilidad",
            num(s.maximum?.value),
            when(s.maximum?.timestamp),
          ],
          [
            Clock3,
            "Hora pico",
            s.peak_hour ? hour(s.peak_hour.label) : "Sin datos",
            "Promedio más alto",
            hrs,
          ],
          [
            TriangleAlert,
            "Posibles incidentes",
            s.incident_count,
            r.anomalies.filter((e) => e.severity === "critical").length +
              " de severidad crítica",
            r.daily.map(
              (d) =>
                r.anomalies.filter((a) => a.start.startsWith(d.label)).length,
            ),
          ],
        ]}
      />
      <div className="middle">
        <Timeline
          rows={r.timeline}
          interval={interval}
          setIntervalValue={change}
          one={f.start === f.end}
          focus={(date) => apply({ ...f, start: date, end: date })}
        />
        <section className="box coverage">
          <div className="row">
            <h2>Cobertura de datos</h2>
            <button className="icon" title="Ver calidad" onClick={() => go(3)}>
              <ArrowUpRight />
            </button>
          </div>
          <div
            className="ring"
            style={{
              background:
                "conic-gradient(#00a18b " +
                (q.coverage_pct || 0) +
                "%, #eaf0f6 0)",
            }}
          >
            <div>
              <b>{pct(q.coverage_pct)}</b>
              <small>del periodo</small>
            </div>
          </div>
          {[
            ["Mediciones recibidas", q.records],
            ["Mediciones faltantes", q.missing],
            ["Interrupciones", q.gap_count],
          ].map(([a, n], i) => (
            <div key={a} className={"row line l" + i}>
              <span>{a}</span>
              <b>{num(n)}</b>
            </div>
          ))}
        </section>
      </div>
      <section className="box strip">
        {[
          [
            TrendingDown,
            "Mínima visibilidad",
            num(s.minimum?.value),
            when(s.minimum?.timestamp),
          ],
          [
            Activity,
            "Mayor caída en 10 s",
            pct(s.largest_drop?.drop_pct),
            when(s.largest_drop?.after.timestamp),
          ],
          [
            Timer,
            "Recuperación promedio",
            duration(s.mttr_seconds),
            s.mttr_sample_size + " eventos completos",
          ],
        ].map(([I, t, v, sub]) => (
          <div key={t}>
            <I />
            <div>
              {t}
              <b>{v}</b>
              <small>{sub}</small>
            </div>
          </div>
        ))}
      </section>
      <div className="lower">
        <Hours
          data={r.hourly}
          choose={(h) => apply({ ...f, from_hour: h, to_hour: h })}
        />
        <Heat
          data={r.heatmap}
          focus={(d, h) =>
            apply({ start: d, end: d, from_hour: h, to_hour: h })
          }
        />
      </div>
      <Events rows={r.anomalies} more={() => go(1)} detail={detail} />
    </>
  );
}
function Events({ rows, more, detail, filter = "all", set }) {
  const matched = rows.filter((e) => filter === "all" || filter === e.severity);
  const events = more ? matched.slice(0, 5) : matched;
  return (
    <section className="box table">
      <div className="row">
        <h2>Posibles incidentes · {matched.length}</h2>
        {more ? (
          <button onClick={more}>
            Ver todos <ArrowRight />
          </button>
        ) : (
          <select
            aria-label="Severidad"
            value={filter}
            onChange={(e) => set(e.target.value)}
          >
            <option value="all">Toda severidad</option>
            {Object.entries(level).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        )}
      </div>
      <p>
        Desviaciones sostenidas de al menos 3 minutos frente a la referencia
        histórica.
      </p>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              {[
                "Inicio",
                "Duración",
                "Caída máxima",
                "Severidad",
                "Estado",
                "Detalle",
              ].map((h) => (
                <th key={h}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {events.map((e) => (
              <tr key={e.id} onClick={() => detail(e)}>
                <td>{when(e.start)}</td>
                <td>{duration(e.observed_seconds)}</td>
                <td>−{pct(e.max_drop_pct)}</td>
                <td>
                  <span className={"tag " + e.severity}>
                    {level[e.severity]}
                  </span>
                </td>
                <td>{e.recovered_at ? "Recuperado" : "Desconocido"}</td>
                <td>
                  <button aria-label={"Detalle " + e.start}>
                    <ChevronRight />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!events.length && <p>Sin incidentes para esta selección.</p>}
    </section>
  );
}
function Quality({ q }) {
  return (
    <>
      <Stats
        items={[
          [
            ShieldCheck,
            "Cobertura",
            pct(q.coverage_pct),
            "Dentro del historial",
          ],
          [Database, "Recibidas", num(q.records), "Lecturas válidas"],
          [Clock3, "Faltantes", num(q.missing), "Intervalos de 10 s"],
          [Activity, "Interrupciones", q.gap_count, "Tramos sin mediciones"],
        ]}
      />
      <section className="box table">
        <h2>Periodos sin información</h2>
        <p>
          Una interrupción del registro no confirma el cierre de las tiendas.
        </p>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Primera ausencia</th>
                <th>Última ausencia</th>
                <th>Duración</th>
                <th>Lecturas faltantes</th>
              </tr>
            </thead>
            <tbody>
              {q.gaps.map((g) => (
                <tr key={g.start}>
                  <td>{when(g.start)}</td>
                  <td>{when(g.last_missing)}</td>
                  <td>{duration(g.seconds)}</td>
                  <td>{num(g.missing)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!q.gaps.length && <p>Sin interrupciones registradas en el rango.</p>}
        {q.full_dataset_source && (
          <p>
            Consolidación completa · {q.full_dataset_source.files} archivos ·{" "}
            {num(q.full_dataset_source.raw_readings)} registros originales ·{" "}
            {num(q.full_dataset_source.duplicates_removed)} duplicados
            eliminados.
          </p>
        )}
      </section>
    </>
  );
}
function Compare({ meta, dates, set }) {
  const req = useData("/comparison?" + new URLSearchParams(dates)),
    r = req.data;
  const labels = [day(dates.first), day(dates.second)];
  return (
    <>
      <section className="box compare">
        <div className="actions">
          {Object.keys(dates).map((k, i) => (
            <label key={k}>
              {["Fecha base", "Segunda fecha", "Desde", "Hasta"][i]}
              <select
                value={dates[k]}
                onChange={(e) =>
                  set({
                    ...dates,
                    [k]: i < 2 ? e.target.value : +e.target.value,
                  })
                }
              >
                {(i < 2 ? meta.dates : hours).map((v) => (
                  <option
                    key={v}
                    value={v}
                    disabled={
                      i === 2
                        ? v > dates.to_hour
                        : i === 3
                          ? v < dates.from_hour
                          : false
                    }
                  >
                    {i < 2 ? day(v) : hour(v)}
                  </option>
                ))}
              </select>
            </label>
          ))}
          <button
            className="icon"
            title="Intercambiar fechas"
            onClick={() =>
              set({ ...dates, first: dates.second, second: dates.first })
            }
          >
            <ArrowLeftRight />
          </button>
        </div>
        <p>
          Se comparan sólo los momentos con lecturas en ambas fechas. Los
          filtros de esta vista son independientes.
        </p>
      </section>
      {r ? (
        <>
          <Stats
            items={[
              [Eye, labels[0], num(r.first_average), "Promedio base"],
              [Eye, labels[1], num(r.second_average), "Segundo promedio"],
              [Activity, "Variación", pct(r.change_pct), "Respecto a la base"],
              [
                Database,
                "Lecturas comunes",
                num(r.matched_records),
                "Por fecha",
              ],
            ]}
          />
          <section className="box graph">
            <div className="row">
              <h2>Promedio por hora</h2>
              <button
                className="icon"
                title="Descargar comparación"
                onClick={() => download(r.hourly, "comparacion")}
              >
                <Download />
              </button>
            </div>
            <div className="legend">
              <span>{labels[0]}</span>
              <span className="purple">{labels[1]}</span>
            </div>
            <Chart
              comparison
              labels={labels}
              rows={r.hourly.map((h) => ({
                ...h,
                value: h.first_average,
                expected: h.second_average,
              }))}
            />
          </section>
        </>
      ) : (
        <Message request={req} />
      )}
    </>
  );
}
function App() {
  const meta = useData("/meta");
  return meta.data ? (
    <Panel meta={meta.data} />
  ) : (
    <main>
      <Message request={meta} />
    </main>
  );
}
function Panel({ meta }) {
  const [severity, setSeverity] = useState("all");
  const [dates, setDates] = useState({
    first: meta.dates[4] || meta.dates[0],
    second: meta.dates[5] || meta.dates.at(-1),
    from_hour: 0,
    to_hour: 23,
  });

  const [page, show] = useState(0),
    [f, set] = useState(defaults(meta)),
    [interval, change] = useState("15min"),
    [modal, open] = useState(null);
  const req = useData(
      page === 2 ? null : "?" + new URLSearchParams({ ...f, interval }),
    ),
    r = req.data;
  function go(n) {
    show(n);
    window.scrollTo(0, 0);
  }
  function apply(v) {
    set(v);
    if (v.start !== v.end && interval === "10s") change("15min");
    open(null);
    window.scrollTo(0, 0);
  }
  const close = () => open(null);
  const filtered = JSON.stringify(f) !== JSON.stringify(defaults(meta));
  const rows = r && [r.timeline, r.anomalies, null, r.quality.gaps][page];
  return (
    <>
      <header>
        <div className="shell">
          <button
            className="brand"
            onClick={() => {
              apply(defaults(meta));
              go(0);
            }}
          >
            <em>Rappi</em>Pulse
          </button>
          <nav>
            {pages.map((p, i) => {
              const I = icons[i];
              return (
                <button
                  key={p}
                  aria-current={i === page ? "page" : undefined}
                  onClick={() => go(i)}
                >
                  <I />
                  {p}
                </button>
              );
            })}
          </nav>
          <div className="actions right">
            <button
              title="Cómo leer el panel"
              className="icon"
              onClick={() => open("help")}
            >
              <CircleHelp />
            </button>
            <span className="avatar">JD</span>
          </div>
        </div>
      </header>
      <main className="shell">
        <div className="hero">
          <div>
            <h1>{titles[page]}</h1>
            <p>
              <Clock3 /> Hora de Bogotá · UTC−5 <span className="sep">/</span>{" "}
              Historial {f.start.slice(0, 4)}
            </p>
          </div>
          {page !== 2 && (
            <div className="actions">
              {filtered && (
                <button
                  className="icon"
                  title="Restablecer filtros"
                  onClick={() => apply(defaults(meta))}
                >
                  <RotateCcw />
                </button>
              )}
              <button className="control" onClick={() => open("filters")}>
                <CalendarDays />
                {day(f.start)}
                {f.start !== f.end ? " – " + day(f.end) : ""}
                {(f.from_hour !== 0 || f.to_hour !== 23) &&
                  " · " + f.from_hour + "–" + f.to_hour + " h"}
                <ChevronDown />
              </button>
              <button className="control" onClick={() => open("filters")}>
                <SlidersHorizontal />
                Filtros
              </button>
              <button
                className="action"
                title="Exportar CSV de esta vista"
                disabled={!rows?.length}
                onClick={() => download(rows, pages[page])}
              >
                <Download />
                Exportar
              </button>
            </div>
          )}
        </div>
        {page === 2 ? (
          <Compare meta={meta} dates={dates} set={setDates} />
        ) : !r ? (
          <Message request={req} />
        ) : page === 0 ? (
          <Overview {...{ r, f, apply, go, interval, change }} detail={open} />
        ) : page === 1 ? (
          <Events
            rows={r.anomalies}
            detail={open}
            filter={severity}
            set={setSeverity}
          />
        ) : (
          <Quality q={r.quality} />
        )}
        <footer>
          Rappi Pulse · Prototipo RappiMakers 2026{" "}
          <button onClick={() => open("help")}>
            Cómo se calculan las métricas
          </button>
        </footer>
      </main>
      <PulseChat
        view={{
          ...f,
          interval,
          page: ["resumen", "incidentes", "comparar", "calidad"][page],
          severity: page === 1 ? severity : "all",
          first: dates.first,
          second: dates.second,
          ...(page === 2
            ? { from_hour: dates.from_hour, to_hour: dates.to_hour }
            : {}),
        }}
        navigate={(a, reset = false) => {
          if (reset) {
            apply(defaults(meta));
            change("15min");
            setSeverity("all");
            setDates({
              first: meta.dates[4] || meta.dates[0],
              second: meta.dates[5] || meta.dates.at(-1),
              from_hour: 0,
              to_hour: 23,
            });
            go(0);
            return;
          }
          const { start, end, from_hour, to_hour } = a;
          if (a.page === "comparar")
            setDates({ first: a.first, second: a.second, from_hour, to_hour });
          else {
            apply({ start, end, from_hour, to_hour });
            change(a.interval);
          }
          setSeverity(a.severity);
          go(["resumen", "incidentes", "comparar", "calidad"].indexOf(a.page));
        }}
      />
      {modal === "filters" && <Filters {...{ meta, f, apply, close }} />}
      {modal === "help" && (
        <Dialog title="Cómo leer el panel" close={close}>
          <p>
            <b>Visibilidad</b> es una medida agregada. No identifica tiendas
            únicas ni indica qué porcentaje está abierto.
          </p>
          <p>
            <b>Esperada</b> es la mediana de la misma hora, minuto y segundo en
            al menos otros tres días del historial.
          </p>
          <p>
            <b>Alerta</b> indica una caída de al menos 20 % y tres veces la
            dispersión robusta (1,4826 × MAD). Cada punto naranja señala un
            intervalo con alguna alerta. Si dura tres minutos seguidos se
            registra un posible incidente.
          </p>
          <p>
            <b>Recuperación</b> mide el tiempo medio hasta salir de alerta en
            eventos completos. Las interrupciones quedan en blanco. La cobertura
            usa una lectura esperada cada 10 segundos entre la primera y la
            última fecha observada.
          </p>
          <p>
            Las minigráficas muestran promedios diarios, promedios por hora e
            inicios de incidentes por día. Exportar descarga la serie agrupada,
            los eventos o los huecos de la vista.
          </p>
        </Dialog>
      )}
      {modal && typeof modal === "object" && (
        <Dialog title="Detalle del incidente" close={close}>
          {[
            ["Inicio", when(modal.start)],
            ["Peor momento", when(modal.worst_at)],
            ["Visibilidad observada", num(modal.actual)],
            ["Referencia", num(modal.expected)],
            ["Caída máxima", pct(modal.max_drop_pct)],
            ["Tiempo dentro del filtro", duration(modal.selected_seconds)],
            [
              "Recuperación",
              modal.recovered_at ? when(modal.recovered_at) : "Sin confirmar",
            ],
          ].map(([k, v]) => (
            <p className="row" key={k}>
              {k}
              <b>{v}</b>
            </p>
          ))}
          <button
            className="action"
            onClick={() => {
              const d = modal.worst_at.slice(0, 10);
              apply({ ...defaults(meta), start: d, end: d });
              change("1min");
              go(0);
            }}
          >
            Ver día en el panel <ArrowRight />
          </button>
        </Dialog>
      )}
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);
