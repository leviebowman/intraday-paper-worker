"""Choose a GitHub environment timer and recover missing intraday workers."""
import datetime as dt
import json
import os
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")


def plan(now):
    local = now.astimezone(ET)
    # The worker consults the exchange calendar for holidays and early closes.
    if local.weekday() < 5 and dt.time(9, 7) <= local.time() < dt.time(16):
        return True, 15
    opening = local.replace(hour=9, minute=7, second=0, microsecond=0)
    if opening < local:
        opening += dt.timedelta(days=1)
    while opening.weekday() >= 5:
        opening += dt.timedelta(days=1)
    minutes = (opening.timestamp() - now.timestamp()) / 60
    return False, next(delay for delay in (720, 90, 15) if delay <= minutes or delay == 15)


def main():
    repo = os.environ["GITHUB_REPOSITORY"]
    base = "https://api.github.com/repos/" + repo + "/actions/workflows/intraday.yml"
    headers = {"Authorization": "Bearer " + os.environ["GH_TOKEN"],
               "Content-Type": "application/json"}
    start, minutes = plan(dt.datetime.now(dt.timezone.utc))
    with open(os.environ["GITHUB_OUTPUT"], "a") as output:
        print(f"minutes={minutes}", file=output)
    if start:
        for status in ("in_progress", "queued", "waiting", "requested", "pending"):
            url = base + "/runs?branch=main&per_page=1&status=" + status
            with urlopen(Request(url, headers=headers), timeout=30) as response:
                if json.load(response)["workflow_runs"]:
                    print("Worker already active or queued")
                    return
        with urlopen(Request(base+"/dispatches", data=b'{"ref":"main"}',
                             headers=headers), timeout=30) as response:
            print("Worker requested", response.status)


if __name__ == "__main__":
    main()
