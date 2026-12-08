"""Autonomous, long-only intraday paper execution. All market API requests are reads."""
import datetime as dt
import json
import math
import subprocess
import time
from urllib.error import HTTPError, URLError

from strategies import NAMES, weights
from market import ET, FEE, START, SYMS, UTC, api, calendar, prices

REF = "refs/heads/paper-intraday-state"
KINDS = [kind for kind in NAMES if kind != "hold"]
MIN = dt.timedelta(minutes=1)


def fresh():
    return {"status": "Awaiting worker", "accounts": {
        k: {"name": NAMES[k][0] + " intraday", "cash": START, "shares": {},
            "equity": START, "fills": 0, "fees": 0.0} for k in KINDS},
        "recent": [], "marks": {}}


def timestamp(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def inputs(opening, now):
    end = now.replace(second=0, microsecond=0)
    start = max(opening, end - 6 * MIN)
    bars = {}
    if end > start:
        rows = api("https://data.alpaca.markets/v2/stocks/bars", symbols=",".join(SYMS),
                   feed="iex", timeframe="1Min", start=start.isoformat(),
                   end=(end-dt.timedelta(microseconds=1)).isoformat(), limit=1000)
        for sym, history in (rows.get("bars") or {}).items():
            by_time = {timestamp(b["t"]): b["c"] for b in history}
            closes = [by_time.get(end-i*MIN) for i in range(6, 0, -1)]
            if all(p and math.isfinite(p) and p > 0 for p in closes):
                bars[sym] = closes
    quotes = api("https://data.alpaca.markets/v2/stocks/quotes/latest",
                 symbols=",".join(SYMS), feed="iex").get("quotes") or {}
    return end, bars, quotes


def step(state, now, opening, closing, end, bars, quotes):
    if not opening <= now < closing or now-end >= MIN or state.get("last_bar") == end.isoformat():
        return
    usable = {}
    for sym, q in quotes.items():
        t, bid, ask = timestamp(q["t"]), q["bp"], q["ap"]
        if (sym in SYMS and max(opening, now-MIN, end) <= t <= now and
                math.isfinite(ask) and 0 < bid <= ask):
            usable[sym] = (bid, ask, q["t"])
            state["marks"][sym] = (bid+ask)/2
    bucket = end.isoformat()
    closing_out = now >= closing-5*MIN
    for kind, a in state["accounts"].items():
        shares = a["shares"]
        equity = a["cash"] + sum(n*state["marks"][s] for s,n in shares.items())
        orders = []
        for sym, (bid, ask, quote_time) in usable.items():
            held = shares.get(sym, 0)
            if closing_out:
                target = 0
            elif sym in bars:
                series = bars[sym]
                rising = series[-1] > sum(series)/len(series)
                if rising and held and state["allocations"][kind][sym] > 0:
                    continue
                target = equity * state["allocations"][kind][sym]/ask if rising else 0
            else:
                continue
            if abs(target-held) > 1e-8:
                orders.append((target-held, sym, bid, ask, quote_time))
        for delta, sym, bid, ask, quote_time in sorted(orders):
            px = ask if delta > 0 else bid
            if delta > 0:
                delta = min(delta, max(0, a["cash"])/(ask*(1+FEE)))
            if abs(delta)*px < 0.01:
                continue
            fee = abs(delta)*px*FEE
            a["cash"] -= delta*px + fee
            shares[sym] = shares.get(sym, 0)+delta
            if shares[sym] < 1e-8:
                del shares[sym]
            a["fees"] += fee
            a["fills"] += 1
            state["recent"].append(dict(account=kind, symbol=sym, shares=delta, price=px,
                                        at=now.isoformat(), quote=quote_time, fee=fee))
        a["equity"] = a["cash"] + sum(n*state["marks"][s] for s,n in shares.items())
    state["recent"] = state["recent"][-150:]
    state.update(last_bar=bucket, quotes_used=len(usable), signals_available=len(bars),
                 checked_at=now.isoformat(), status="Closing positions" if closing_out else "Monitoring")


def git(*args, data=None):
    return subprocess.run(["git", *args], input=data, text=True, capture_output=True,
                          check=True).stdout.strip()


def restore():
    if git("ls-remote", "--heads", "origin", REF):
        git("fetch", "-q", "--depth=1", "origin", REF)
        return json.loads(git("show", "FETCH_HEAD:state.json")), git("rev-parse", "FETCH_HEAD")
    return fresh(), None


def checkpoint(state, parent):
    blob = git("hash-object", "-w", "--stdin", data=json.dumps(state, allow_nan=False))
    tree = git("mktree", data="100644 blob "+blob+"\tstate.json\n")
    commit = git("commit-tree", tree, *(["-p", parent] if parent else []),
                 "-m", "Checkpoint intraday paper accounts")
    git("push", "origin", commit+":"+REF)
    return commit


def main():
    state, parent = restore()
    now = dt.datetime.now(UTC)
    today = now.astimezone(ET).date()
    sessions = calendar(today, today+dt.timedelta(days=12))
    day, opening, closing = next(row for row in sessions if row[2]>now)
    expected = state.get("next_open")
    if expected:
        expected_day = timestamp(expected).astimezone(ET).date().isoformat()
        if expected_day < day and state.get("session") != expected_day:
            state["last_missed_session"] = expected_day
    if now < opening-25*MIN:
        # Avoid repeated deployments from backup triggers outside the session.
        if state.get("next_open") != opening.isoformat() or state["status"] != "Market closed":
            state.update(status="Market closed", next_open=opening.isoformat(), checked_at=now.isoformat())
            checkpoint(state, parent)
        return
    if now < opening:
        time.sleep((opening-now).total_seconds())
    if state.get("session") != day:
        history = calendar(today-dt.timedelta(days=455), today)
        dates = [r[0] for r in history]
        previous = prices(dates[0], opening.replace(hour=0, minute=0).isoformat())
        state.update(session=day, allocations={k:weights(k,SYMS,dates,len(dates)-1,previous)
                                               for k in KINDS}, last_bar=None)
    state.update(session_open=opening.isoformat(), session_close=closing.isoformat(), next_open=None)
    deadline = min(closing, dt.datetime.now(UTC)+dt.timedelta(hours=3,minutes=35))
    while dt.datetime.now(UTC)<deadline:
        try:
            end, bars, quotes = inputs(opening, dt.datetime.now(UTC))
            now = dt.datetime.now(UTC)
            if now >= closing:
                break
            if state.get("last_bar") != end.isoformat():
                step(state, now, opening, closing, end, bars, quotes)
                parent = checkpoint(state, parent)
        except (HTTPError, URLError, TimeoutError) as exc:
            print("Market data unavailable:", type(exc).__name__, flush=True)
        now = dt.datetime.now(UTC)
        wake = min(deadline, now.replace(second=0, microsecond=0)+MIN+dt.timedelta(seconds=10))
        time.sleep(max(0,(wake-now).total_seconds()))
    if dt.datetime.now(UTC)>=closing:
        state["status"] = "Market closed"
        state["next_open"] = next(r[1].isoformat() for r in sessions if r[1]>closing)
        state["closed_at"] = dt.datetime.now(UTC).isoformat()
        parent = checkpoint(state,parent)


if __name__ == "__main__":
    main()
