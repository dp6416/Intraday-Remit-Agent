"""ENTSO-E fetching, short summaries and a time-limited cache (not named entsoe, which would shadow the package)."""

import sys
import time

import pandas as pd
from entsoe import EntsoePandasClient

from remit_agent import config

_CACHE: dict[str, tuple[float, str]] = {}   # key -> (fetched_at_epoch, summary_text)

_TZ = config.TIMEZONE
_MAX_ROWS = 10


def _client() -> EntsoePandasClient:
    """Create an ENTSO-E client using the configured API token."""
    if not config.ENTSOE_API_TOKEN:
        raise RuntimeError("ENTSOE_API_TOKEN is not set")
    # Fail fast: without these, a 599 error makes the library wait 60 s before retrying (measured: 112 s for one call).
    return EntsoePandasClient(
        api_key=config.ENTSOE_API_TOKEN,
        retry_count=1,
        retry_delay=1,
        timeout=config.ENTSOE_TIMEOUT_S,
    )


def fetch_day_ahead_prices(zone: str, day: str) -> str:
    """Compact summary text: zone, date, min / average / max EUR/MWh, and the first few values with timestamps.
    Moves: build tz-aware start/end Timestamps for the day; client.query_day_ahead_prices(zone, start=, end=);
    summarise the pandas Series into a few lines. NEVER return the raw DataFrame."""
    start = pd.Timestamp(day, tz=_TZ).normalize()
    end = start + pd.Timedelta(days=1)
    series = _client().query_day_ahead_prices(zone, start=start, end=end)
    if isinstance(series, pd.DataFrame):
        series = series.iloc[:, 0]
    series = pd.to_numeric(series, errors="coerce").dropna()
    series = series[series.index < end]   # the API also returns the first point of the next day
    if series.empty:
        return f"{zone} {day}: no day-ahead prices returned."
    head = ", ".join(
        f"{pd.Timestamp(ts).strftime('%H:%M')}={val:.2f}"
        for ts, val in list(series.items())[:4]
    )
    return (
        f"{zone} {day} day-ahead prices (EUR/MWh): "
        f"min {series.min():.2f} / avg {series.mean():.2f} / max {series.max():.2f}\n"
        f"First values: {head}"
    )


def fetch_flows(from_zone: str, to_zone: str, day: str) -> str:
    """client.query_crossborder_flows(from, to, start, end) -> summary: latest value with its timestamp, min/avg/max MW."""
    start = pd.Timestamp(day, tz=_TZ).normalize()
    end = start + pd.Timedelta(days=1)
    series = _client().query_crossborder_flows(from_zone, to_zone, start=start, end=end)
    if isinstance(series, pd.DataFrame):
        series = series.iloc[:, 0]
    series = pd.to_numeric(series, errors="coerce").dropna()
    if series.empty:
        return f"{from_zone}->{to_zone} {day}: no cross-border flows returned."
    latest_ts = pd.Timestamp(series.index[-1]).strftime("%Y-%m-%d %H:%M")
    latest_val = float(series.iloc[-1])
    return (
        f"{from_zone}->{to_zone} {day} flows (MW): "
        f"latest {latest_val:.1f} at {latest_ts} | "
        f"min {series.min():.1f} / avg {series.mean():.1f} / max {series.max():.1f}"
    )


def fetch_unavailability(country: str, start: str, end: str) -> str:
    """client.query_unavailability_of_generation_units(...) -> a short list: unit name, capacity MW, start/end, status.
    Cap the list (e.g. 10 rows) and say how many were omitted."""
    start_ts = pd.Timestamp(start)
    end_ts = pd.Timestamp(end)
    start_tz = start_ts.tz_localize(_TZ) if start_ts.tzinfo is None else start_ts.tz_convert(_TZ)
    end_tz = end_ts.tz_localize(_TZ) if end_ts.tzinfo is None else end_ts.tz_convert(_TZ)
    df = _client().query_unavailability_of_generation_units(country, start=start_tz, end=end_tz)
    if df is None or getattr(df, "empty", True):
        return f"{country} ({start} to {end}): no unavailability records."
    # ENTSO-E keeps old versions and cancelled notices: keep the latest revision of each notice, drop cancelled ones.
    df = df.sort_values("revision").drop_duplicates("mrid", keep="last")
    df = df[df["docstatus"].fillna("") != "Cancelled"]
    df = df[(df["start"] < end_tz) & (df["end"] > start_tz)]   # ENTSO-E returns whole notices: keep those overlapping the window
    if df.empty:
        return f"{country} ({start} to {end}): no active unavailability records."
    df = df.assign(
        _unplanned=df["businesstype"].fillna("").str.contains("nplanned|orced", regex=True),
        _power=pd.to_numeric(df["nominal_power"], errors="coerce").fillna(0),
    ).sort_values(["_unplanned", "_power"], ascending=[False, False])
    lines = [f"{country} unavailability ({start} to {end}, {len(df)} active notices, unplanned first, largest first):"]
    for _, row in df.iloc[:_MAX_ROWS].iterrows():
        unit = row.get("production_resource_psr_name") or row.get("production_resource_name") or "unknown"
        owner = row.get("production_resource_name") or ""
        cap = pd.to_numeric(row.get("nominal_power"), errors="coerce")
        avail = pd.to_numeric(row.get("avail_qty"), errors="coerce")
        cap_str = f"{cap:.0f} MW" if pd.notna(cap) else "? MW"
        avail_str = f", available {avail:.0f} MW" if pd.notna(avail) else ""
        lines.append(
            f"- {unit} ({owner}): nominal {cap_str}{avail_str}, {row.get('businesstype')}, "
            f"{str(row.get('start'))[:16]} to {str(row.get('end'))[:16]}"
        )
    omitted = len(df) - _MAX_ROWS
    if omitted > 0:
        lines.append(f"...and {omitted} more omitted.")
    return "\n".join(lines)


def cached(key: str, fetch_fn) -> str:
    """Return the cached summary if younger than config.ENTSOE_CACHE_TTL_S, tagged 'cached, fetched HH:MM'.
    Otherwise call fetch_fn, store it, return it tagged 'live, took X.X s'.
    If fetch_fn raises: return the stale cached value tagged 'STALE snapshot from HH:MM', or if none,
    a clear 'ENTSO-E unavailable' message. NEVER include the request URL or token in any message."""
    ttl = getattr(config, "ENTSOE_CACHE_TTL_S", 900)
    now = time.time()
    entry = _CACHE.get(key)
    if entry is not None:
        fetched_at, summary = entry
        hhmm = time.strftime("%H:%M", time.localtime(fetched_at))
        if (now - fetched_at) < ttl:
            return f"{summary} (cached, fetched {hhmm})"
    t0 = time.perf_counter()
    try:
        summary = fetch_fn()
    except Exception as exc:  # noqa: BLE001 - never send the exception text on: it can contain the request URL
        print(f"[remit_agent] ENTSO-E fetch failed: {type(exc).__name__}", file=sys.stderr)
        if entry is not None:
            fetched_at, summary = entry
            hhmm = time.strftime("%H:%M", time.localtime(fetched_at))
            return f"{summary} (STALE snapshot from {hhmm})"
        if not config.ENTSOE_API_TOKEN:
            return "ENTSO-E is not configured (missing ENTSOE_API_TOKEN)."
        return "ENTSO-E data is unavailable right now (timeout or error). Do not guess values."
    elapsed = time.perf_counter() - t0
    fetched_at = time.time()
    _CACHE[key] = (fetched_at, summary)
    return f"{summary} (live, took {elapsed:.1f} s)"