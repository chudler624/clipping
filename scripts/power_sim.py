"""Power of the E1 formal bar (95% episode-clustered CI lower bound > 50%, >= 30 decided pairs) under a simple model.

Model (ASSUMPTIONS, stated so they can be challenged): a clip's mean rating = base + episode effect + arm effect + clip
noise, with episode SD, clip SD and the arm gap in rating points on a 1-7 scale. Raters are averaged first, so the clip
is the unit. Uses clipcore.rating.compare, the same code that scores the real data.
"""
import random
import sys

sys.path.insert(0, ".")
from clipcore import rating as R


def sim(n_ep, gap, per_arm=5, ep_sd=0.8, clip_sd=1.2, runs=150, n_boot=250, seed=1, formal_min_ep=None):
    rng = random.Random(seed)
    passes = pilots = 0
    for _ in range(runs):
        by = {}
        for e in range(n_ep):
            eff = rng.gauss(0, ep_sd)
            by[f"e{e}"] = {"X": [rng.gauss(4 + eff + gap, clip_sd) for _ in range(per_arm)],
                           "Y": [rng.gauss(4 + eff, clip_sd) for _ in range(per_arm)]}
        res = R.compare(by, "X", "Y", n_boot=n_boot, seed=rng.randrange(10**6))
        passes += res.status == "pass"
        pilots += res.status == "pilot"
    return passes / runs, pilots / runs


if __name__ == "__main__":
    print("episodes | gap (rating points) | P(formal pass) | P(labeled pilot)")
    for gap in (0.5, 1.0, 1.5):
        for n_ep in (3, 6, 8, 10, 12):
            p, pi = sim(n_ep, gap)
            print(f"{n_ep:>8} | {gap:>19} | {p:>14.0%} | {pi:>15.0%}")
