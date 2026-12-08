import datetime as dt
from copy import deepcopy
import unittest

from intraday import MIN, UTC, fresh, step


class PaperExecution(unittest.TestCase):
    def test_forward_only(self):
        opening = dt.datetime(2026,12,8,14,30,tzinfo=UTC)
        closing = opening + 390*MIN
        state = fresh()
        state["allocations"] = {k: {"AAPL": .5} for k in state["accounts"]}
        def tick(end, prices, bid=100, ask=101, delay=0):
            now = end+dt.timedelta(seconds=10)
            quote = {"t": (now-delay*MIN).isoformat(),"bp":bid,"ap":ask}
            step(state, now, opening, closing, end, {"AAPL":prices},{"AAPL":quote})
        rising = [98,99,99,100,100,101]
        falling = rising[::-1]
        first = opening+6*MIN
        tick(first, rising, delay=2)
        a = state["accounts"]["original"]
        self.assertEqual(a["fills"],0)
        tick(first+MIN, rising)
        self.assertEqual(a["fills"],1)
        self.assertEqual(state["recent"][-1]["price"],101)
        before = deepcopy(state)
        tick(first+MIN, falling)
        self.assertEqual(before,state)
        tick(first+2*MIN, falling)
        self.assertEqual(a["fills"],2)
        self.assertFalse(a["shares"])
        self.assertAlmostEqual(a["equity"],100000-50000/101-a["fees"])
        tick(first+3*MIN, rising)
        tick(closing-5*MIN, rising)
        self.assertFalse(a["shares"])
        before = deepcopy(state)
        tick(closing, rising)
        self.assertEqual(before,state)

if __name__ == "__main__":
    unittest.main()
