"""Timestamped paper ledger. Only read-only market data and calendar endpoints are used."""
import datetime as dt
import json
import os
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
ET = ZoneInfo("America/New_York")
UTC = dt.timezone.utc
SYMS = ["AAPL","AMZN","AVGO","BRK.B","GOOGL","META","MSFT","NVDA","TSLA","WMT"]
START = 100000
FEE = .0005

def api(url, **params):
    req = Request(url+"?"+urlencode(params), headers={
        "APCA-API-KEY-ID": os.environ["ALPACA_API_KEY"],
        "APCA-API-SECRET-KEY": os.environ["ALPACA_SECRET_KEY"]})
    with urlopen(req, timeout=35) as response:
        return json.load(response)

def calendar(start,end):
    rows=api("https://paper-api.alpaca.markets/v2/calendar",start=start,end=end)
    def stamp(row,key):
        return dt.datetime.fromisoformat(row["date"]+"T"+row[key]).replace(tzinfo=ET)
    return [(row["date"],stamp(row,"open"),stamp(row,"close")) for row in rows]

def prices(start,end):
    params=dict(symbols=",".join(SYMS),start=start,end=end,timeframe="1Day",feed="sip",adjustment="split",limit=10000)
    result={}
    while True:
        page=api("https://data.alpaca.markets/v2/stocks/bars",**params)
        for sym,rows in page["bars"].items():
            for row in rows:
                assert row["o"]>0 and row["c"]>0
                result.setdefault(row["t"][:10],{})[sym]=(row["o"],row["c"])
        if not page.get("next_page_token"):return result
        params["page_token"]=page["next_page_token"]

