"""Targets for independent forward-only comparison accounts."""
from statistics import stdev
from math import sqrt

NAMES = {
    "original": ("Algo X 1.0", "Equal weight · 20% volatility target"),
    "momentum": ("Relative momentum", "Top three by 12–1 month momentum · monthly selection"),
    "equal": ("Equal weight", "Ten stocks · equal weights restored daily"),
    "hold": ("Buy and hold", "Ten equal initial allocations · holdings drift"),
    "vol15": ("Volatility cap 15%", "Equal weight · 15% volatility target"),
    "trend": ("10-month trend", "One-tenth in each stock above its 10-month closing average"),
}

def weights(kind, symbols, dates, i, bars):
    n=len(symbols)
    if kind in ("equal","hold"):
        return dict.fromkeys(symbols,1/n)
    if kind in ("original","vol15"):
        history=[bars[d] for d in dates[i-22:i]]
        returns=[sum(b[s][1]/a[s][1]-1 for s in symbols)/n for a,b in zip(history,history[1:])]
        vol=stdev(returns)*sqrt(252)
        target=.2 if kind=="original" else .15
        return dict.fromkeys(symbols,min(1,target/vol)/n if vol else 1/n)
    day=dates[i]
    end=next(j for j in range(i-1,-1,-1) if dates[j][:7]!=day[:7])
    if kind=="momentum":
        if end<252:raise ValueError("Incomplete momentum history")
        ranked=sorted(symbols,key=lambda s:(-bars[dates[end-21]][s][1]/bars[dates[end-252]][s][1],s))
        return {s:(1/3 if s in ranked[:3] else 0.) for s in symbols}
    if kind!="trend":raise ValueError(kind)
    month_ends={}
    for d in dates[:end+1]:month_ends[d[:7]]=d
    last=list(month_ends.values())[-10:]
    if len(last)!=10:raise ValueError("Incomplete trend history")
    return {s:float(bars[last[-1]][s][1]>sum(bars[d][s][1] for d in last)/10)/n for s in symbols}
