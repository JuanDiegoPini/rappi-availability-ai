"""Cálculos compartidos por el dashboard y futuras herramientas de conversación."""
from functools import lru_cache
import numpy as np
from core.data_loader import SERIES, SOURCE
from services.anomaly_service import detect, incidents, runs

T = SERIES.index
X = SERIES.to_numpy(dtype=float)
VALID = np.isfinite(X)
DAY = T.strftime("%Y-%m-%d").to_numpy()
DATES = list(dict.fromkeys(DAY))
HOUR = T.hour.to_numpy()
SLOT = HOUR * 360 + T.minute.to_numpy() * 6 + T.second.to_numpy() // 10
REF, FLAG = detect(X, SLOT)
BUCKETS = {"10s": 1, "1min": 6, "5min": 30, "15min": 90, "1h": 360, "1d": 8640}


def stamp(i):
    return T[int(i)].isoformat()


def avg(values):
    clean = values[np.isfinite(values)]
    return round(float(clean.mean()), 2) if len(clean) else None


def select(start, end, from_hour, to_hour):
    return ((DAY >= start) & (DAY <= end) & (HOUR >= from_hour) & (HOUR <= to_hour))


def quality(mask):
    total = int(mask.sum())
    count = int((VALID & mask).sum())
    gaps = [dict(start=stamp(a), last_missing=stamp(b-1), missing=int(b-a), seconds=int(b-a)*10)
            for a,b in runs(mask & ~VALID)]
    return dict(records=count, expected_records=total, missing=total-count,
                coverage_pct=round(count*100/total, 2) if total else None,
                gap_count=len(gaps), gaps=gaps, full_dataset_source=SOURCE)


def groups(mask, keys, labels):
    result = []
    for label in labels:
        subset = mask & (keys == label)
        data = X[subset]
        n = int(np.isfinite(data).sum())
        result.append(dict(label=label, average=avg(data), records=n,
                           coverage_pct=round(100*n/len(data), 2) if len(data) else None))
    return result


def summary(mask, events, hourly, q):
    ids = np.flatnonzero(mask & VALID)
    def point(i):
        return dict(timestamp=stamp(i), value=int(X[i]))
    # Sólo se comparan vecinos observados dentro de la selección.
    ok = mask & VALID
    idx = np.flatnonzero(ok[1:] & ok[:-1] & (X[:-1] > 0)) + 1
    fall = None
    if len(idx):
        pct = (1-X[idx]/X[idx-1])*100
        if pct.max() > 0:
            i = idx[pct.argmax()]
            fall = dict(before=point(i-1), after=point(i), drop_pct=round(float(pct.max()), 4))
    hours = [row for row in hourly if row["records"]]
    times = [e["observed_seconds"] for e in events if e["included_in_mttr"]]
    return dict(average=avg(X[ids]), maximum=point(ids[X[ids].argmax()]) if len(ids) else None,
                minimum=point(ids[X[ids].argmin()]) if len(ids) else None,
                peak_hour=max(hours, key=lambda row: row["average"], default=None),
                largest_drop=fall, incident_count=len(events),
                mttr_seconds=avg(np.array(times)), mttr_sample_size=len(times),
                coverage_pct=q["coverage_pct"], records=len(ids))


def timeline(mask, interval):
    # Se cortan los bloques en cada interrupción, incluso al agrupar por día.
    size = BUCKETS[interval]
    block = np.arange(len(X)) + int(SLOT[0])
    bucket = block // size
    state = np.where(mask, VALID.astype(int), -1)
    split = (state[1:] != state[:-1]) | ((bucket[1:] != bucket[:-1]) & (state[1:] == 1))
    edges = np.r_[0, np.flatnonzero(split)+1, len(X)]
    out = []
    segment = 0
    for a,b in zip(edges[:-1], edges[1:]):
        if state[a] != 1:
            segment += 1
            if state[a] == 0:
                out.append(dict(timestamp=stamp(a), last=stamp(b-1), value=None, expected=None,
                                anomaly=False, records=0, segment=None))
            continue
        out.append(dict(timestamp=stamp(a), last=stamp(b-1), value=avg(X[a:b]),
                        expected=avg(REF[a:b]), anomaly=bool(FLAG[a:b].any()),
                        records=int(b-a), segment=segment))
    return out


@lru_cache(maxsize=8)
def report(start, end, from_hour, to_hour):
    mask = select(start, end, from_hour, to_hour)
    days = [d for d in DATES if start <= d <= end]
    hours = range(from_hour, to_hour+1)
    hourly = groups(mask, HOUR, hours)
    daily = groups(mask, DAY, days)
    heatmap = []
    for d in days:
        active = mask & (DAY == d)
        for row in groups(active, HOUR, hours):
            heatmap.append(dict(date=d, hour=row.pop("label"), **row))
    q = quality(mask)
    events = incidents(X, REF, FLAG, mask, stamp)
    return dict(summary=summary(mask, events, hourly, q), hourly=hourly, daily=daily,
                heatmap=heatmap, anomalies=events, quality=q)


def compare(first, second, from_hour, to_hour):
    def day_values(d):
        data = np.full(8640, np.nan)
        m = select(d, d, from_hour, to_hour)
        data[SLOT[m]] = X[m]
        return data
    a, b = day_values(first), day_values(second)
    common = np.isfinite(a) & np.isfinite(b)
    def stats(m):
        left, right = a[m], b[m]
        change = None
        if len(left) and left.mean() > 0:
            change = round(float((right.mean()/left.mean()-1)*100), 3)
        return dict(first_average=avg(left), second_average=avg(right),
                    change_pct=change, matched_records=len(left))
    hours = np.arange(8640)//360
    return dict(first=first, second=second, **stats(common),
                hourly=[dict(hour=h, **stats(common & (hours == h)))
                        for h in range(from_hour, to_hour+1)])
