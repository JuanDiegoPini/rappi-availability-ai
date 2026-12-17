"""Referencia retrospectiva. Cada fecha se excluye de su propia comparación."""
import warnings
import numpy as np


def detect(values, slots):
    # Cada fila corresponde a un día, cada columna a una hora exacta.
    day = np.cumsum(np.r_[False, np.diff(slots) < 0])
    grid = np.full((int(day[-1]) + 1, 8640), np.nan)
    grid[day, slots] = values
    ref = np.full_like(grid, np.nan)
    spread = ref.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        for i in range(len(grid)):
            other = np.delete(grid, i, axis=0)
            if len(other) < 3:
                continue
            middle = np.nanmedian(other, axis=0)
            middle[np.isfinite(other).sum(axis=0) < 3] = np.nan
            ref[i] = middle
            spread[i] = 1.4826 * np.nanmedian(abs(other - middle), axis=0)
    expected = ref[day, slots]
    threshold = np.maximum(0.2 * expected, 3 * spread[day, slots])
    flag = (expected > 0) & (expected - values >= threshold)
    return expected, flag


def runs(mask):
    changes = np.flatnonzero(np.diff(np.r_[False, mask, False]))
    return changes.reshape(-1, 2)


def incidents(x, expected, flag, selected, stamp):
    items = []
    for a, b in runs(flag):
        if b - a < 18:
            continue
        overlap = np.flatnonzero(selected[a:b]) + a
        if not len(overlap):
            continue
        drop = 100 * (1 - x[overlap] / expected[overlap])
        worst = int(overlap[drop.argmax()])
        severity = "critical" if drop.max() >= 50 else "high" if drop.max() >= 30 else "medium"
        recovered = bool(b < len(x) and np.isfinite(x[b]) and np.isfinite(expected[b]) and expected[b] > 0)
        complete = bool(recovered and selected[b] and len(overlap) == b-a and a > 0
                        and np.isfinite(x[a-1]) and np.isfinite(expected[a-1]) and expected[a-1] > 0)
        items.append(dict(id=stamp(a), start=stamp(a), last_anomaly=stamp(b-1),
                          recovered_at=stamp(b) if recovered else None,
                          status="recovered" if recovered else "unknown",
                          observed_seconds=int(b-a)*10, selected_seconds=len(overlap)*10,
                          max_drop_pct=round(float(drop.max()), 2), worst_at=stamp(worst),
                          actual=int(x[worst]), expected=float(expected[worst]),
                          severity=severity, included_in_mttr=complete))
    return items
