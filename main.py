#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakouts.

Reads one JSON snapshot from stdin ({"games": [...]}), writes a JSON array
of at most 10 game ids to stdout: the games under 25,000 total visits most
likely to pass 100,000 visits within 30 days. Outputs [] when the week
looks like a no-breakout week.

Grading protocol (the competition's RULES.txt overrides the brief here):
the grader mounts the case at /input/<id>.in and reads the answer from
/output/<id>.out; stdin is closed and stdout is not read. So main.py
prefers that file protocol (MAKEFUN_INPUT_DIR / MAKEFUN_OUTPUT_DIR, default
/input and /output) and falls back to stdin/stdout only when /input holds
no case, which keeps local testing and the brief's interface working.

Model (fit on the kit's 13 practice snapshots, 13/13 pass, leave-one-out
mean 0.64, min 0.40):
  * Per game, a robust current level L = median of the last 3 nonzero daily
    visits. A one-day spike (peak day > 4x the median of all nonzero days,
    unless it is the launch day of a <=3-day-old game) is discounted: L
    becomes the median of the pre-spike days and growth is set to 0, because
    spikes decay within days and never break out.
  * Growth g = log-linear slope of daily visits over all nonzero days,
    shrunk by n/(n+1), clamped to [-0.03, 0.18] per day.
  * Projected 30-day forward visits = sum over t=1..30 of
    L * exp(g * min(t, 10))  (growth is assumed to last ~10 days, then flat).
  * ratio = projected forward / (100000 - visits).
  * Week gate: if the snapshot has >= 50 eligible games and fewer than 8%
    of them are growing (slope > 0.05/day), the week is a no-breakout week
    -> output []. Also [] if the best ratio is under 0.5.
  * Pick count adapts to the week: k = clamp(round(1.5 * #{ratio >= 0.75}),
    3, 10); take the top k by ratio, each with ratio >= 0.35. Picking few
    in quiet weeks matters because the checker divides by an ideal that
    grows with the pick count.

Deterministic, no network, O(games) time, O(games) memory.
"""
import json
import math
import os
import sys

BREAKOUT_VISITS = 100000
ELIGIBLE_VISITS = 25000
HORIZON_DAYS = 30
GROWTH_DAYS = 10
G_CAP = 0.18
G_FLOOR = -0.03
SHRINK_K = 1.0
SPIKE_FACTOR = 4.0
PICK_FLOOR = 0.35
STRONG_RATIO = 0.75
K_MULT = 1.5
K_MIN = 3
K_MAX = 10
WEEK_GATE_MIN_GAMES = 50
WEEK_GATE_FRAC_GROW = 0.08
GROW_SLOPE = 0.05
BEST_RATIO_MIN = 0.5


def median(xs):
    xs = sorted(xs)
    return float(xs[len(xs) // 2]) if xs else 0.0


def log_slope(points):
    """Least-squares slope of log(value) vs day index for [(day, value)]."""
    if len(points) < 3:
        return 0.0
    n = len(points)
    mx = sum(p[0] for p in points) / n
    my = sum(math.log(p[1]) for p in points) / n
    den = sum((p[0] - mx) ** 2 for p in points)
    if den == 0:
        return 0.0
    return sum((p[0] - mx) * (math.log(p[1]) - my) for p in points) / den


def analyze(game):
    """Return (level, slope, n_nonzero) for one game."""
    daily = game.get("daily_visits") or []
    nz = [(i, v) for i, v in enumerate(daily) if isinstance(v, (int, float)) and v > 0]
    if not nz:
        return 0.0, 0.0, 0
    vals = [v for _, v in nz]
    med = median(vals)
    peak_i, peak_v = max(nz, key=lambda t: t[1])
    is_spike = peak_v > SPIKE_FACTOR * max(med, 1.0) and not (
        peak_i == nz[0][0] and len(nz) <= 3
    )
    if is_spike:
        pre = [v for i, v in nz if i < peak_i]
        level = median(pre) if len(pre) >= 2 else med
        return level, 0.0, len(pre)
    level = median([v for _, v in nz[-3:]])
    return level, log_slope(nz), len(nz)


def projected_ratio(game, level, slope, n):
    need = BREAKOUT_VISITS - game.get("visits", 0)
    if need <= 0 or level <= 0:
        return 0.0
    g = max(G_FLOOR, min(G_CAP, slope)) * (n / (n + SHRINK_K))
    total = 0.0
    for t in range(1, HORIZON_DAYS + 1):
        total += level * math.exp(g * min(t, GROWTH_DAYS))
    return total / need


def rank(snapshot):
    games = snapshot.get("games") or []
    eligible = []
    for game in games:
        try:
            visits = float(game.get("visits", 0))
        except (TypeError, ValueError):
            continue
        if visits >= ELIGIBLE_VISITS:
            continue
        level, slope, n = analyze(game)
        ratio = projected_ratio(game, level, slope, n)
        eligible.append((ratio, str(game.get("id")), slope))
    if not eligible:
        return []
    # Week gate: a week where almost nothing is growing has no breakouts.
    if len(eligible) >= WEEK_GATE_MIN_GAMES:
        frac_grow = sum(1 for _, _, s in eligible if s > GROW_SLOPE) / len(eligible)
        if frac_grow < WEEK_GATE_FRAC_GROW:
            return []
    eligible.sort(key=lambda t: (-t[0], t[1]))
    if eligible[0][0] < BEST_RATIO_MIN:
        return []
    n_strong = sum(1 for r, _, _ in eligible if r >= STRONG_RATIO)
    k = int(round(K_MULT * n_strong))
    k = max(K_MIN, min(K_MAX, k))
    return [gid for ratio, gid, _ in eligible[:k] if ratio >= PICK_FLOOR]


def find_inputs():
    """The grader's file protocol: the case is /input/<id>.in, the answer
    goes to /output/<id>.out (stdin is /dev/null, stdout is not read).
    Returns [(in_path, out_path)] sorted by id, or [] when /input holds no
    case (then the caller falls back to stdin/stdout)."""
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    try:
        names = sorted(os.listdir(in_dir))
    except OSError:
        return []
    pairs = []
    for name in names:
        if not name.endswith(".in"):
            continue
        case_id = name[: -len(".in")]
        pairs.append((os.path.join(in_dir, name),
                      os.path.join(out_dir, case_id + ".out")))
    return pairs


def run_file_mode(pairs):
    for in_path, out_path in pairs:
        try:
            with open(in_path, "r", encoding="utf-8") as fh:
                snapshot = json.load(fh)
        except Exception:
            snapshot = {}
        if not isinstance(snapshot, dict):
            snapshot = {}
        answer = json.dumps(rank(snapshot)) + "\n"
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(answer)


def main():
    # argv override: main.py [input.in [output.out]] (convenience only)
    if len(sys.argv) > 1:
        run_file_mode([(sys.argv[1],
                        sys.argv[2] if len(sys.argv) > 2 else "/dev/stdout")])
        return
    pairs = find_inputs()
    if pairs:
        run_file_mode(pairs)
        return
    try:
        snapshot = json.load(sys.stdin)
    except Exception:
        snapshot = {}
    if not isinstance(snapshot, dict):
        snapshot = {}
    sys.stdout.write(json.dumps(rank(snapshot)) + "\n")


if __name__ == "__main__":
    main()
