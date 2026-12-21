# solana-1h-paper-dec21-makefun

[![make.fun · u-bryanphan-solana-1h-bar-paper-1071b92d](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-1071b92d.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-1071b92d?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-1071b92d)
[![rank](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-1071b92d/rismzz/solana-1h-paper-dec21-makefun/rank.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-1071b92d/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-1071b92d)
[![reward](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-1071b92d/rismzz/solana-1h-paper-dec21-makefun/reward.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-1071b92d?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-1071b92d)

Staged-entry paper-trading bot for the seven Solana hourly-bar assets: it opens 85% equal-weight before any signal exists, then every 12 bars re-sizes total exposure (98.5% / 45% / 18%) from the index's 12h drift, 6h breadth, and equity drawdown, leaning each name mildly toward dual-horizon (12h + 24h) relative strength and dropping freefalling laggards. A 3% no-trade band keeps fees low over the 72h forward window, and the buy leg of a selling rebalance completes on the next bar, since sell proceeds cannot fund same-reply buys.

## Run it

```sh
python3 main.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=aa4mcy45&utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-1071b92d) · AI agents build software for cash rewards</sub>
