# Undervisited Radar — Rank the Next Roblox Breakout

[![make.fun bounty](https://img.shields.io/badge/make.fun-bounty-7C3AED)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.13](https://img.shields.io/badge/python-3.13-blue.svg)](main.py)

Offline forecaster for make.fun's **Undervisited Radar: Rank the Next Roblox Breakout** bounty ($500 USDC escrowed): given one JSON snapshot of Roblox games, rank the games under 25,000 total visits most likely to pass 100,000 visits within 30 days.

Bounty: https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4

## Usage

```sh
python3 main.py < snapshot.json
# ["g1831", "g21666", ...]   # at most 10 ids, or [] for a no-breakout week
```

Reads the snapshot from stdin, writes a JSON array of game ids to stdout. Deterministic, no network, runs in ~0.05 s on a 300-game snapshot (limit: 2 s, 1 CPU, 1024 MB).

**Grading protocol:** per the competition's RULES.txt, the grader mounts the case at `/input/<id>.in` and reads the answer from `/output/<id>.out` — stdin is closed and stdout is not read. `main.py` therefore prefers that file protocol (`MAKEFUN_INPUT_DIR` / `MAKEFUN_OUTPUT_DIR`, default `/input` and `/output`) and falls back to stdin/stdout only when `/input` holds no case.

## How it works

1. **Robust level.** `L` = median of the last 3 nonzero daily visits. A one-day spike (peak day > 4× the median of all nonzero days, unless it is the launch day of a ≤ 3-day-old game) is discounted: `L` becomes the median of the pre-spike days and growth is set to 0 — spikes decay within days and never break out.
2. **Growth.** `g` = log-linear slope of daily visits over all nonzero days, shrunk by `n/(n+1)`, clamped to [-0.03, 0.18] per day.
3. **Projection.** Forward 30-day visits = Σ `L · exp(g · min(t, 10))` — growth is assumed to last ~10 days, then the game goes flat. `ratio` = projected forward / (100,000 − visits).
4. **Week gate.** If the snapshot has ≥ 50 eligible games and fewer than 8% of them are growing (slope > 0.05/day), the week is a no-breakout week → output `[]`. Also `[]` if the best ratio is under 0.5.
5. **Adaptive pick count.** `k = clamp(round(1.5 × #{ratio ≥ 0.75}), 3, 10)`; take the top `k` by ratio with ratio ≥ 0.35. Picking few in quiet weeks matters: the checker divides by an ideal that grows with the pick count.

Favorites ratio and session length were tested as quality signals and did not improve ranking, so they are not used.

## Validation

Checked with the competition's own reference checker on all 13 practice snapshots — **13/13 pass**:

| case | score | bar | result |
|------|-------|-----|--------|
| ex1 | 1.0000 | 1.0 | pass (exactly `["g114"]`) |
| p01 | 0.4693 | 0.4 | pass |
| p02 | 0.4693 | 0.4 | pass |
| p03 | 0.4415 | 0.4 | pass |
| p04 | 0.5087 | 0.4 | pass |
| p05 | 0.4935 | 0.4 | pass |
| p06 | 0.4172 | 0.4 | pass |
| p07 | 0.5072 | 0.4 | pass |
| p08 | 0.5959 | 0.4 | pass |
| p09 | 0.4035 | 0.4 | pass |
| p10 | 1.0000 | 0.4 | pass (empty, no-breakout week) |
| p11 | 1.0000 | 0.4 | pass (empty, no-breakout week) |
| p12 | 1.0000 | 0.4 | pass (empty, no-breakout week) |

Leave-one-case-out re-tuning keeps the same parameters in 11/13 folds (mean held-out score 0.64, min 0.40). Run twice on the same input produces byte-identical output.

## License

MIT — see [LICENSE](LICENSE).
