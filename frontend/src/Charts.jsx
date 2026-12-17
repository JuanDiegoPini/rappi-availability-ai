import { useState, useRef, useEffect } from "react";
import { day, hour, num, pct, when, intervals } from "./pulse";
import { Maximize2, Minimize2 } from "lucide-react";
export function Spark({ arr }) {
  const a = arr.filter(Number.isFinite);
  if (a.length < 2) return null;
  const min = Math.min(...a),
    span = Math.max(...a) - min || 1;
  return (
    <svg viewBox="0 0 98 35" className="spark" aria-hidden>
      {arr.map((v, i) =>
        v == null ? null : (
          <rect
            key={i}
            x={(i * 98) / arr.length}
            width={75 / arr.length}
            rx="1.7"
            y={30 - ((v - min) * 28) / span}
            height={5 + ((v - min) * 28) / span}
            fill="currentColor"
            opacity={0.28 + ((v - min) * 0.68) / span}
          />
        ),
      )}
    </svg>
  );
}
const ms = (t) => Date.parse(t);
export function Chart({
  rows,
  comparison = false,
  labels,
  showRef = true,
  showDots = true,
  onPoint,
}) {
  const [hover, set] = useState(null),
    ref = useRef(null);
  const [w, width] = useState(800);
  useEffect(() => {
    const obs = new ResizeObserver(([e]) =>
      width(Math.max(210, Math.round(e.contentRect.width))),
    );
    obs.observe(ref.current);
    return () => obs.disconnect();
  }, []);
  const h = 248,
    left = 41,
    right = w - 14,
    base = h - 31,
    top = 13;
  const t = rows.map((r, i) => (comparison ? i : ms(r.timestamp)));
  const start = t[0],
    end = comparison ? t.length - 1 : ms(rows.at(-1)?.last);
  const x = (i) =>
    left +
    (right - left) * (end === start ? 0.5 : (t[i] - start) / (end - start));
  const max = Math.max(
    1,
    ...rows.map((r) => Math.max(r.value || 0, showRef ? r.expected || 0 : 0)),
  );
  const unit = 10 ** Math.floor(Math.log10(max / 4)),
    step = Math.ceil(max / 4 / unit) * unit;
  const y = (v) => base - (v / (step * 4)) * (base - top);
  function paths(key, fill) {
    const groups = [];
    let g;
    rows.forEach((r, i) => {
      if (r[key] == null) {
        g = null;
        return;
      }
      if (!g || r.segment !== rows[i - 1]?.segment) {
        g = [];
        groups.push(g);
      }
      g.push([x(i), y(r[key])]);
      if (
        !comparison &&
        ms(r.last) > t[i] &&
        (r.segment !== rows[i + 1]?.segment || rows[i + 1]?.[key] == null)
      ) {
        g.push([
          left + ((right - left) * (ms(r.last) - start)) / (end - start),
          y(r[key]),
        ]);
      }
    });
    return groups.map((p, i) =>
      p.length === 1 ? (
        <circle key={i} cx={p[0][0]} cy={p[0][1]} r="3" fill={fill} />
      ) : (
        <g key={i}>
          {key === "value" && !comparison && (
            <path
              d={
                "M" +
                p.join(" L") +
                " L" +
                p.at(-1)[0] +
                "," +
                base +
                " H" +
                p[0][0] +
                " Z"
              }
              fill="url(#wash)"
            />
          )}
          <path
            d={"M" + p.join(" L")}
            fill="none"
            stroke={fill}
            strokeWidth={key === "value" ? 2.6 : 2}
            strokeDasharray={
              key === "expected" && !comparison ? "5 5" : undefined
            }
            strokeLinejoin="round"
            strokeLinecap="round"
          />
        </g>
      ),
    );
  }
  const count = Math.min(rows.length, w < 500 ? 4 : w < 850 ? 7 : 11);
  const i = hover,
    cur = rows[i];
  const short = (v) =>
    v >= 1e6
      ? num(v / 1e6, 2) + " M"
      : v >= 1000
        ? num(v / 1000, 1) + " k"
        : num(v, 2);
  function move(e) {
    const pos = e.clientX - ref.current.getBoundingClientRect().left;
    let best = 0;
    for (let k = 1; k < rows.length; k++) if (x(k) <= pos) best = k;
    if (
      comparison &&
      best < rows.length - 1 &&
      pos - x(best) > x(best + 1) - pos
    )
      best++;
    set(best);
  }
  return (
    <div className="plot" ref={ref}>
      {!rows.some((r) => r.value != null) ? (
        <div className="empty">Sin mediciones para esta selección</div>
      ) : (
        <>
          <svg
            width={w}
            height={h}
            onPointerMove={move}
            onPointerLeave={() => set(null)}
            onClick={() => cur && onPoint?.(cur)}
            role="img"
            aria-label={labels.join(" y ")}
            style={{ cursor: onPoint ? "crosshair" : "default" }}
          >
            <defs>
              <linearGradient id="wash" x2="0" y2="1">
                <stop stopColor="#21b8a0" stopOpacity=".25" />
                <stop offset="100%" stopColor="#21b8a0" stopOpacity=".015" />
              </linearGradient>
            </defs>
            {[0, 1, 2, 3, 4].map((n) => (
              <g key={n}>
                <line
                  x1={left}
                  x2={right}
                  y1={y(n * step)}
                  y2={y(n * step)}
                  stroke="#dfe5ef"
                  strokeDasharray="3 4"
                />
                <text x={left - 8} y={y(n * step) + 4} textAnchor="end">
                  {short(n * step)}
                </text>
              </g>
            ))}
            {Array.from({ length: count }, (_, k) => {
              const f = count === 1 ? 0.5 : k / (count - 1),
                j = Math.round(f * (rows.length - 1));
              const date = comparison
                ? ""
                : new Date(start + (end - start) * f - 18000000).toISOString();
              return (
                <text
                  key={k}
                  x={comparison ? x(j) : left + f * (right - left)}
                  textAnchor={
                    k === 0 ? "start" : k === count - 1 ? "end" : "middle"
                  }
                  y={h - 6}
                >
                  {comparison
                    ? hour(rows[j].hour)
                    : end - start > 86400000
                      ? day(date)
                      : date.slice(11, 16)}
                </text>
              );
            })}
            {showRef && paths("expected", "#6b75cb")}
            {paths("value", "#009d85")}
            {showDots &&
              rows.map(
                (r, k) =>
                  r.anomaly && (
                    <circle
                      key={k}
                      cx={x(k)}
                      cy={y(r.value)}
                      r="3.5"
                      fill="#ff502d"
                      stroke="#fff"
                      strokeWidth="1"
                    />
                  ),
              )}
            {cur && (
              <g>
                <line
                  x1={x(i)}
                  x2={x(i)}
                  y1={top}
                  y2={base}
                  stroke="#8892ae"
                  strokeDasharray="3 3"
                />
                {cur.value != null && (
                  <circle
                    cx={x(i)}
                    cy={y(cur.value)}
                    r="5"
                    fill="#009d85"
                    stroke="white"
                    strokeWidth="2"
                  />
                )}
              </g>
            )}
          </svg>
          {cur && (
            <div
              className="tip"
              style={{
                left: Math.max(
                  0,
                  Math.min(w - 200, x(i) + (x(i) > w / 2 ? -207 : 8)),
                ),
              }}
            >
              <b>{comparison ? hour(cur.hour) : when(cur.timestamp)}</b>
              <div>
                {labels[0]} · {num(cur.value)}
              </div>
              {showRef && (
                <div>
                  {labels[1]} · {num(cur.expected)}
                </div>
              )}
              {cur.anomaly && <strong>Desviación detectada</strong>}
              {!comparison && cur.records > 0 && (
                <small>
                  {num(cur.records)} lecturas · Clic para ver el día
                </small>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
export function Timeline({ rows, interval, setIntervalValue, one, focus }) {
  const [reference, show] = useState(true),
    [dots, mark] = useState(true),
    [large, expand] = useState(false);
  return (
    <section className={"box graph " + (large ? "wide" : "")}>
      <div className="row">
        <h2>Evolución de visibilidad</h2>
        <div className="actions">
          <select
            aria-label="Agrupación"
            value={interval}
            onChange={(e) => setIntervalValue(e.target.value)}
          >
            {Object.entries(intervals).map(([k, v]) => (
              <option key={k} disabled={!one && k === "10s"} value={k}>
                {v}
              </option>
            ))}
          </select>
          <button
            className="icon"
            title={large ? "Reducir" : "Ampliar"}
            onClick={() => expand(!large)}
          >
            {large ? <Minimize2 /> : <Maximize2 />}
          </button>
        </div>
      </div>
      <div className="legend">
        <span>Observada</span>
        <button
          className={reference ? "ref" : "ref off"}
          onClick={() => show(!reference)}
        >
          Esperada
        </button>
        <button
          className={dots ? "dot" : "dot off"}
          onClick={() => mark(!dots)}
        >
          Anomalía
        </button>
      </div>
      <Chart
        rows={rows}
        labels={["Observada", "Esperada"]}
        showRef={reference}
        showDots={dots}
        onPoint={(r) => r.value != null && focus(r.timestamp.slice(0, 10))}
      />
    </section>
  );
}
export function Hours({ data, choose }) {
  const max = Math.max(1, ...data.map((r) => r.average || 0));
  const [active, set] = useState(null);
  const pick =
    data.find((r) => r.label === active) || data.find((r) => r.average === max);
  return (
    <section className="box">
      <h2>Visibilidad por hora</h2>
      <p>
        {pick
          ? hour(pick.label) + " · " + num(pick.average) + " en promedio"
          : "Sin mediciones"}
      </p>
      <div className="bars" onMouseLeave={() => set(null)}>
        {data.map((r) => (
          <button
            key={r.label}
            title={hour(r.label) + " · " + num(r.average)}
            onFocus={() => set(r.label)}
            onMouseEnter={() => set(r.label)}
            onClick={() => choose(r.label)}
          >
            <i
              style={{
                height: Math.max(2, (r.average / max) * 100) + "%",
                background:
                  r.average == null
                    ? "#e8eaf1"
                    : r.label === pick?.label
                      ? "#ff441f"
                      : "#747ed9",
              }}
            />
            <small>{r.label % 3 === 0 || data.length < 9 ? r.label : ""}</small>
          </button>
        ))}
      </div>
    </section>
  );
}
export function Heat({ data, focus }) {
  const days = [...new Set(data.map((r) => r.date))],
    hs = [...new Set(data.map((r) => r.hour))];
  const max = Math.max(1, ...data.map((r) => r.average || 0));
  const [active, set] = useState(null);
  return (
    <section className="box heat">
      <div className="row">
        <h2>Mapa de calor</h2>
        <span className="scale">
          Menor <i /> Mayor
        </span>
      </div>
      <p>
        {active
          ? day(active.date) +
            " · " +
            hour(active.hour) +
            " · " +
            num(active.average) +
            " · Cobertura " +
            pct(active.coverage_pct)
          : "Selecciona una celda para ver esa hora."}
      </p>
      <div className="scroll">
        <div
          className="matrix"
          style={{
            gridTemplateColumns: "44px repeat(" + hs.length + ",1fr)",
            minWidth: 44 + hs.length * 15,
          }}
          onMouseLeave={() => set(null)}
        >
          <span />
          {hs.map((h) => (
            <small key={h}>{h % 3 === 0 || hs.length < 8 ? h : ""}</small>
          ))}
          {days.map((d) => (
            <div className="contents" key={d}>
              <small>{day(d)}</small>
              {data
                .filter((r) => r.date === d)
                .map((r) => (
                  <button
                    key={r.hour}
                    aria-label={
                      day(d) + " " + hour(r.hour) + " " + num(r.average)
                    }
                    onMouseEnter={() => set(r)}
                    onFocus={() => set(r)}
                    onClick={() => focus(d, r.hour)}
                    style={{
                      background:
                        r.average == null
                          ? "#edf0f5"
                          : "hsl(170 73% " +
                            (93 - (62 * r.average) / max) +
                            "%)",
                    }}
                  />
                ))}
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
