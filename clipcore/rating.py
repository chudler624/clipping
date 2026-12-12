"""Blind rating sessions (a static HTML page, no server) and cluster-aware scoring.

Statistics note: clips from the same episode are correlated, every clip appears in many arm-vs-arm pairs, and raters
see the same clips, so treating each pair or rating as independent would inflate the sample size. Here the *clip*
(mean over raters) is the unit, and confidence intervals resample **episodes first, then clips within episodes**.
With fewer than FORMAL_MIN_EPISODES episodes a result is labeled "pilot" whatever its p-value-like strength.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

FORMAL_MIN_EPISODES = 6
FORMAL_MIN_DECIDED = 30


@dataclass
class SessionClip:
    moment: str
    episode: str
    arms: list
    path: Path
    start: float = 0.0


@dataclass
class PairItem:
    pair_id: str
    label_a: str
    label_b: str
    path_a: Path
    path_b: Path


@dataclass
class ABResult:
    wins: int
    losses: int
    ties: int
    decided: int
    win_share: "float | None"
    ci_low: "float | None"
    ci_high: "float | None"
    n_episodes: int
    n_clips_x: int
    n_clips_y: int
    status: str


# ------------------------------------------------------------------------------------------------ sessions
_STYLE = ("body{font-family:system-ui,sans-serif;max-width:560px;margin:1rem auto;padding:0 1rem}"
          "video{width:100%;max-height:70vh;background:#000}.row{margin:.4rem 0}button{padding:.5rem 1rem}"
          ".yn label{margin-right:1rem}")


def _clip_html(order: list[str], sid: str) -> str:
    items = json.dumps(order)
    return f"""<!doctype html><meta charset="utf-8"><title>Rate clips</title><style>{_STYLE}</style>
<h2>Rate each clip</h2>
<p>Your name: <input id="rater" placeholder="your name"> <button id="start">Start</button>
 <button id="fresh">Start fresh</button> <span id="prog"></span></p>
<div id="app" style="display:none"><div id="card"></div>
<p><button id="prev">Back</button> <button id="next">Next</button> <button id="export">Export results</button></p></div>
<script>
const SID='{sid}',ORDER={items};let i=0,R={{}},rater='',KEY='';
function render(){{const c=ORDER[i],r=R[c]||{{}};
document.getElementById('prog').textContent=(i+1)+' / '+ORDER.length;
document.getElementById('card').innerHTML='<video src="'+c+'.mp4" controls loop playsinline></video>'+
'<div class="row">Overall (1 = poor, 7 = excellent): '+[1,2,3,4,5,6,7].map(n=>'<label><input type="radio" name="o" value="'+n+'"'+(r.overall==n?' checked':'')+'>'+n+'</label>').join(' ')+'</div>'+
'<div class="yn row">'+[['understandable','Understandable without context?'],['keep_watching','Would keep watching after 3 s?'],['send','Would send it to someone?']].map(q=>'<label><input type="checkbox" data-q="'+q[0]+'"'+(r[q[0]]?' checked':'')+'>'+q[1]+'</label>').join('<br>')+'</div>';}}
function save(){{if(!KEY)return;const c=ORDER[i],o=document.querySelector('input[name=o]:checked');const r={{clip:c,overall:o?+o.value:null}};
document.querySelectorAll('[data-q]').forEach(e=>r[e.dataset.q]=e.checked);R[c]=r;localStorage.setItem(KEY,JSON.stringify(R));}}
document.getElementById('start').onclick=()=>{{const n=document.getElementById('rater').value.trim();
if(!n||/^anonymous$/i.test(n)){{alert('Please enter your own name first.');return;}}
rater=n;KEY='ratings:'+SID+':'+rater;R=JSON.parse(localStorage.getItem(KEY)||'{{}}');i=0;
document.getElementById('rater').disabled=true;document.getElementById('app').style.display='block';render();}};
document.getElementById('fresh').onclick=()=>{{const n=document.getElementById('rater').value.trim();
if(n&&confirm('Delete the saved ratings for '+n+' in this session?')){{localStorage.removeItem('ratings:'+SID+':'+n);location.reload();}}}};
document.getElementById('next').onclick=()=>{{save();if(i<ORDER.length-1)i++;render();}};
document.getElementById('prev').onclick=()=>{{save();if(i>0)i--;render();}};
document.getElementById('export').onclick=()=>{{save();
const blob=new Blob([JSON.stringify({{session:SID,rater:rater,ratings:Object.values(R).filter(x=>ORDER.includes(x.clip))}},null,1)],{{type:'application/json'}});
const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='ratings_'+rater+'.json';a.click();}};
</script>"""


def _pair_html(pair_ids: list[str], sid: str) -> str:
    items = json.dumps(pair_ids)
    return f"""<!doctype html><meta charset="utf-8"><title>Compare clips</title><style>{_STYLE}.two{{display:flex;gap:.5rem}}.two div{{flex:1}}</style>
<h2>Which clip is better?</h2>
<p>Your name: <input id="rater" placeholder="your name"> <button id="start">Start</button>
 <button id="fresh">Start fresh</button> <span id="prog"></span></p>
<div id="app" style="display:none"><div id="card"></div>
<p><button id="prev">Back</button> <button id="next">Next</button> <button id="export">Export results</button></p></div>
<script>
const SID='{sid}',ORDER={items};let i=0,R={{}},rater='',KEY='';
function render(){{const p=ORDER[i],r=R[p]||{{}};document.getElementById('prog').textContent=(i+1)+' / '+ORDER.length;
document.getElementById('card').innerHTML='<div class="two"><div><video src="pair_'+p+'_left.mp4" controls loop playsinline></video></div><div><video src="pair_'+p+'_right.mp4" controls loop playsinline></video></div></div>'+
'<div class="row">'+['left','right','tie'].map(c=>'<label><input type="radio" name="c" value="'+c+'"'+(r.choice==c?' checked':'')+'> '+c+'</label>').join(' ')+'</div>';}}
function save(){{if(!KEY)return;const p=ORDER[i],o=document.querySelector('input[name=c]:checked');if(o){{R[p]={{pair:p,choice:o.value}};localStorage.setItem(KEY,JSON.stringify(R));}}}}
document.getElementById('start').onclick=()=>{{const n=document.getElementById('rater').value.trim();
if(!n||/^anonymous$/i.test(n)){{alert('Please enter your own name first.');return;}}
rater=n;KEY='choices:'+SID+':'+rater;R=JSON.parse(localStorage.getItem(KEY)||'{{}}');i=0;
document.getElementById('rater').disabled=true;document.getElementById('app').style.display='block';render();}};
document.getElementById('fresh').onclick=()=>{{const n=document.getElementById('rater').value.trim();
if(n&&confirm('Delete the saved choices for '+n+' in this session?')){{localStorage.removeItem('choices:'+SID+':'+n);location.reload();}}}};
document.getElementById('next').onclick=()=>{{save();if(i<ORDER.length-1)i++;render();}};
document.getElementById('prev').onclick=()=>{{save();if(i>0)i--;render();}};
document.getElementById('export').onclick=()=>{{save();
const blob=new Blob([JSON.stringify({{session:SID,rater:rater,choices:Object.values(R).filter(x=>ORDER.includes(x.pair))}},null,1)],{{type:'application/json'}});
const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='choices_'+rater+'.json';a.click();}};
</script>"""


def _session_id(seed: int, parts: list) -> str:
    """Deterministic id for a session (seed + its contents), so browser storage can never collide across sessions."""
    return hashlib.sha1(json.dumps([seed, parts], sort_keys=True).encode()).hexdigest()[:10]


def key_path(session_dir: Path) -> Path:
    """The answer key lives NEXT TO the rater folder, never inside it (the folder is what raters are given)."""
    d = Path(session_dir)
    return d.parent / f"{d.name}.key.json"


def build_session(clips: list[SessionClip], out_dir: Path, seed: int, repeat_frac: float = 0.1) -> Path:
    """Single-clip rating page. Files are copied under neutral names; the answer key (``<folder>.key.json``, beside the folder, never inside it)
    maps them back to moment, episode and arms. ~10% of clips are shown a second time to measure rater consistency."""
    rng = random.Random(seed)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    base = list(clips)
    rng.shuffle(base)
    repeats = rng.sample(base, round(repeat_frac * len(base)))
    entries = [(c, False) for c in base] + [(c, True) for c in repeats]
    rng.shuffle(entries)
    first_id: dict[int, str] = {}
    for pos, (c, is_rep) in enumerate(entries):
        if not is_rep:
            first_id[id(c)] = f"c{pos + 1:03d}"
    key = {"seed": seed, "session_id": _session_id(seed, [[c.moment, c.episode, list(c.arms)] for c in base]),
           "clips": {}, "order": []}
    for pos, (c, is_rep) in enumerate(entries):
        cid = f"c{pos + 1:03d}"
        shutil.copyfile(c.path, out / f"{cid}.mp4")
        key["clips"][cid] = {"moment": c.moment, "episode": c.episode, "arms": list(c.arms)}
        if is_rep:
            key["clips"][cid]["repeat_of"] = first_id[id(c)]
        key["order"].append(cid)
    key_path(out).write_text(json.dumps(key, indent=1), encoding="utf-8")
    index = out / "index.html"
    index.write_text(_clip_html(key["order"], key["session_id"]), encoding="utf-8")
    return index


def build_pair_session(items: list[PairItem], out_dir: Path, seed: int) -> Path:
    """Side-by-side comparison page; which side is which method is randomized per pair and kept only in the answer key beside the folder."""
    for it in items:
        if not re.fullmatch(r"[A-Za-z0-9_-]+", it.pair_id):
            raise ValueError(f"pair id {it.pair_id!r} must be neutral ASCII (letters, digits, - _)")
    rng = random.Random(seed)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    order = list(items)
    rng.shuffle(order)
    key = {"seed": seed, "session_id": _session_id(seed, [it.pair_id for it in items]), "pairs": {}}
    for it in order:
        flip = rng.random() < 0.5
        left, right = (it.path_b, it.path_a) if flip else (it.path_a, it.path_b)
        shutil.copyfile(left, out / f"pair_{it.pair_id}_left.mp4")
        shutil.copyfile(right, out / f"pair_{it.pair_id}_right.mp4")
        key["pairs"][it.pair_id] = {"left": it.label_b if flip else it.label_a,
                                    "right": it.label_a if flip else it.label_b}
    key_path(out).write_text(json.dumps(key, indent=1), encoding="utf-8")
    index = out / "index.html"
    index.write_text(_pair_html([it.pair_id for it in order], key["session_id"]), encoding="utf-8")
    return index


# ------------------------------------------------------------------------------------------------ scoring
def validate_results(results: list[dict], key: dict) -> None:
    """Refuse exports that would silently corrupt the analysis: unnamed or duplicate raters (their ratings would be
    merged) and exports from a different session (stale browser data)."""
    names = set()
    for r in results:
        n = str(r.get("rater", "")).strip().lower()
        if not n or n == "anonymous":
            raise ValueError("every export needs the rater's own name (got an empty or 'anonymous' rater)")
        if n in names:
            raise ValueError(f"duplicate rater name {r['rater']!r}: two raters' exports would be merged")
        names.add(n)
        if key.get("session_id") and r.get("session") != key["session_id"]:
            raise ValueError(f"rater {r['rater']!r}: export is from a different session "
                             f"({r.get('session')!r} != {key['session_id']!r})")


def _first_ratings(results: list[dict], key: dict) -> dict[str, dict[str, float]]:
    """rater -> {clip_id: overall} for original (non-repeat) clips."""
    validate_results(results, key)
    originals = {c for c, v in key["clips"].items() if not v.get("repeat_of")}
    out: dict[str, dict[str, float]] = {}
    for r in results:
        d = out.setdefault(r["rater"], {})
        for x in r["ratings"]:
            if x["clip"] in originals and x.get("overall") is not None:
                d[x["clip"]] = float(x["overall"])
    return out


def clip_scores(results: list[dict], key: dict) -> dict[str, float]:
    """Mean over raters of each original clip's overall rating. Repeats are not separate observations."""
    per = _first_ratings(results, key)
    scores = {}
    for cid, v in key["clips"].items():
        if v.get("repeat_of"):
            continue
        vals = [d[cid] for d in per.values() if cid in d]
        if vals:
            scores[cid] = sum(vals) / len(vals)
    return scores


def incomplete_raters(results: list[dict], key: dict) -> dict[str, list[str]]:
    per = _first_ratings(results, key)
    originals = [c for c, v in key["clips"].items() if not v.get("repeat_of")]
    return {r: [c for c in originals if c not in d] for r, d in per.items() if any(c not in d for c in originals)}


def episode_arm_scores(scores: dict[str, float], key: dict) -> dict[str, dict[str, list[float]]]:
    by: dict[str, dict[str, list[float]]] = {}
    for cid, v in key["clips"].items():
        if cid not in scores:
            continue
        for arm in v["arms"]:
            by.setdefault(v["episode"], {}).setdefault(arm, []).append(scores[cid])
    return by


def win_counts(xs: list[float], ys: list[float]) -> tuple[int, int, int]:
    w = sum(1 for x in xs for y in ys if x > y)
    l = sum(1 for x in xs for y in ys if x < y)
    return w, l, len(xs) * len(ys) - w - l


def win_share(wins: int, losses: int) -> "float | None":
    return wins / (wins + losses) if wins + losses else None


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (c - h) / d, (c + h) / d


def _episodes(by_ep: dict, x: str, y: str) -> dict[str, tuple[list, list]]:
    return {e: (a[x], a[y]) for e, a in by_ep.items() if a.get(x) and a.get(y)}


def cluster_bootstrap_ci(by_ep: dict, arm_x: str, arm_y: str, n_boot: int = 2000, seed: int = 0,
                         alpha: float = 0.05) -> "tuple[float, float] | None":
    """95% percentile CI for the pooled win share: resample episodes with replacement, then clips of each arm within
    each drawn episode with replacement."""
    eps = _episodes(by_ep, arm_x, arm_y)
    if not eps:
        return None
    rng = random.Random(seed)
    names = list(eps)
    shares = []
    for _ in range(n_boot):
        w = l = 0
        for _e in range(len(names)):
            xs, ys = eps[rng.choice(names)]
            bx = [rng.choice(xs) for _ in xs]
            by = [rng.choice(ys) for _ in ys]
            a, b, _t = win_counts(bx, by)
            w, l = w + a, l + b
        s = win_share(w, l)
        if s is not None:
            shares.append(s)
    if not shares:
        return None
    shares.sort()
    return shares[int(alpha / 2 * len(shares))], shares[min(len(shares) - 1, int((1 - alpha / 2) * len(shares)))]


def compare(by_ep: dict, arm_x: str, arm_y: str, n_boot: int = 2000, seed: int = 0) -> ABResult:
    eps = _episodes(by_ep, arm_x, arm_y)
    w = l = t = 0
    for xs, ys in eps.values():
        a, b, c = win_counts(xs, ys)
        w, l, t = w + a, l + b, t + c
    ci = cluster_bootstrap_ci(by_ep, arm_x, arm_y, n_boot, seed)
    share = win_share(w, l)
    lo, hi = ci if ci else (None, None)
    if len(eps) < FORMAL_MIN_EPISODES or (w + l) < FORMAL_MIN_DECIDED or share is None:
        status = "pilot"
    elif lo > 0.5:
        status = "pass"
    elif hi < 0.5:
        status = "fail"
    else:
        status = "inconclusive"
    return ABResult(w, l, t, w + l, share, lo, hi, len(eps), sum(len(x) for x, _ in eps.values()),
                    sum(len(y) for _, y in eps.values()), status)


def _ranks(v: list[float]) -> list[float]:
    order = sorted(range(len(v)), key=lambda i: v[i])
    r = [0.0] * len(v)
    i = 0
    while i < len(v):
        j = i
        while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(x: list[float], y: list[float]) -> "float | None":
    rx, ry = _ranks(list(x)), _ranks(list(y))
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    sx = math.sqrt(sum((a - mx) ** 2 for a in rx))
    sy = math.sqrt(sum((b - my) ** 2 for b in ry))
    if sx == 0 or sy == 0:
        return None
    return sum((a - mx) * (b - my) for a, b in zip(rx, ry)) / (sx * sy)


def rater_consistency(results: list[dict], key: dict) -> "float | None":
    """Share of repeated clips a rater scored within 1 point of their first rating."""
    ok = tot = 0
    for r in results:
        got = {x["clip"]: x.get("overall") for x in r["ratings"]}
        for cid, v in key["clips"].items():
            o = v.get("repeat_of")
            if o and got.get(cid) is not None and got.get(o) is not None:
                tot += 1
                ok += abs(got[cid] - got[o]) <= 1
    return ok / tot if tot else None


def pair_preferences(results: list[dict], pairkey: dict, label: str) -> dict[str, float]:
    """Per pair: share of raters preferring ``label`` (tie counts 0.5)."""
    votes: dict[str, list[float]] = {}
    for r in results:
        for c in r["choices"]:
            sides = pairkey["pairs"][c["pair"]]
            if c["choice"] == "tie":
                v = 0.5
            else:
                v = 1.0 if sides[c["choice"]] == label else 0.0
            votes.setdefault(c["pair"], []).append(v)
    return {p: sum(v) / len(v) for p, v in votes.items()}


def bootstrap_mean_ci(values: list[float], n_boot: int = 2000, seed: int = 0) -> tuple[float, float]:
    rng = random.Random(seed)
    means = sorted(sum(rng.choice(values) for _ in values) / len(values) for _ in range(n_boot))
    return means[int(0.025 * n_boot)], means[min(n_boot - 1, int(0.975 * n_boot))]
