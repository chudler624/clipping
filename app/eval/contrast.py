"""WCAG contrast of every text colour on every surface used by the Review Studio (tokens copied from frontend/src/styles.css). Fails if any pair is below 4.5:1."""
import re, sys
from pathlib import Path
css = (Path(__file__).resolve().parents[1] / "frontend" / "src" / "styles.css").read_text(encoding="utf8")
tok = dict(re.findall(r"--([a-z0-9-]+):\s*(#[0-9a-fA-F]{6})", css))
def lum(h):
    r, g, b = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)
def cr(a, b):
    hi, lo = sorted([lum(a), lum(b)], reverse=True); return (hi + 0.05) / (lo + 0.05)
surfaces = ["bg", "panel", "panel2", "sel", "rail"]; text = ["ink", "ink2", "ink3", "tally", "ok", "warn", "bad", "ai"]
worst = min((cr(tok[t], tok[s]), t, s) for t in text for s in surfaces)
for t in text: print(f"{t:6}", "  ".join(f"{s} {cr(tok[t], tok[s]):.2f}" for s in surfaces))
print(f"tally-ink on tally {cr(tok['tally-ink'], tok['tally']):.2f}\nworst text pair: {worst[1]} on {worst[2]} = {worst[0]:.2f}")
sys.exit(0 if worst[0] >= 4.5 and cr(tok['tally-ink'], tok['tally']) >= 4.5 else 1)
