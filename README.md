# Intraday paper worker

GitHub Actions starts a simulation for the regular US equity session using Alpaca's exchange calendar. Two consecutive runner shifts cover a full day. Additional scheduled triggers provide recovery opportunities if GitHub delays a start. The dashboard only reads published state.

Five independent $100,000 accounts use daily allocation limits and a one-minute entry/exit rule. An entry requires six consecutive completed IEX one-minute bars and a last close above their average. A move to or below that average signals an exit. Trades use a contemporaneous IEX quote with a 0.05% fee per side. The final five minutes are reserved for exits. Missing data, delayed starts and shift handoffs can leave gaps. Missed signals are skipped; unfilled positions remain visible. These intraday variants have their own forward records.

The worker checkpoints each evaluated minute to the paper-intraday-state branch. Each checkpoint contains balances, cumulative fill counts, holdings, and recent fills. The commit history preserves older snapshots. Only simulated account data and timestamps are published. The workflow reads market data with repository secrets ALPACA_API_KEY and ALPACA_SECRET_KEY. It has no broker order submission code.

Run python -m unittest locally. Linux includes time zone data; Windows may require tzdata.
