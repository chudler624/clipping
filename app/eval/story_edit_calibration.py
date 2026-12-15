"""Calibration of the editorial rubric against the owner's REAL decisions (read from a copy of the owner database used by e2e/score_real.py).
No weights are tuned here: the report only records agreement, disagreement and possible explanations for the owner to review.
Usage: story_edit_calibration.py <assessments json> <out markdown>"""
import json, sqlite3, sys
from pathlib import Path
APP = Path(__file__).resolve().parents[1]
rows = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
out = Path(sys.argv[2])
db = sqlite3.connect(f"file:{(APP / 'data-e2e-story' / 'clipops.sqlite3').as_posix()}?mode=ro", uri=True)
revs = {}
for code, ins, st in db.execute("select cl.code, r.instruction, r.status from revision_request r join clip cl on cl.id=r.clip_id order by r.created_at"):
    revs.setdefault(code, []).append((ins, st))
dec = {}
for vid, d in db.execute("select version_id, decision from approval order by decided_at"):
    dec[vid] = d
final = {}
for r in rows:
    final[r["code"]] = r                                    # later version overwrites: the clip's CURRENT version carries the decision
cur = {code: r for code, r in final.items()}
decided = {c: dec.get(r["version_id"]) for c, r in cur.items()}
def label(d): return {"approve": "keep", "defer": "fix", None: "no decision"}.get(d, d)
scored = sorted(cur.values(), key=lambda r: -r["awarded"])
rank = {r["code"]: i + 1 for i, r in enumerate(scored)}
keep = [c for c, d in decided.items() if d == "approve"]; fix = [c for c, d in decided.items() if d == "defer"]
pairs = [(k, f) for k in keep for f in fix]
agree = sum(1 for k, f in pairs if cur[k]["awarded"] > cur[f]["awarded"]); tie = sum(1 for k, f in pairs if cur[k]["awarded"] == cur[f]["awarded"])
lines = ["# Editorial score calibration against the owner's decisions", "", f"Rubric `editorial-v1`; assessments: `{Path(sys.argv[1]).name}` (real local-model run on the real Serhant clips, isolated copy of the owner database; the owner's records were not written).",
         "Decisions: **keep** = approved, **fix** = deferred, from the persisted approval records. Clips with no decision are listed but not counted. Owner approvals were made on the current version of each clip.", "",
         f"**Small sample warning:** {len(keep)} keep and {len(fix)} fix decisions. This report can show direction, not accuracy. Scores are provisional (coverage below), and no weight was changed to fit these decisions.", "",
         "| Rank | Clip (version) | Owner decision | Points | Coverage | Largest deductions |", "|---|---|---|---|---|---|"]
for r in scored:
    ded = []
    for c in r["criteria"]:
        for a in c["aspects"]:
            if a["status"] == "assessed" and a["awarded"] is not None and a["max"] - a["awarded"] >= 1.5:
                ded.append(f"{a['label']} ({a['awarded']:g}/{a['max']})")
    lines.append(f"| {rank[r['code']]} | {r['code']} v{r['version']} {r['headline'][:40]} | {label(decided[r['code']])} | {r['awarded']:g}/{r['coverage']*100:.0f} | {r['coverage']:.0%} | {'; '.join(ded[:3]) or 'none above 1.5 points'} |")
lines += ["", "## Agreement", ""]
if pairs:
    lines.append(f"Keep-versus-fix pairs: {len(pairs)}. The kept clip scored higher in {agree}, tied in {tie}, lower in {len(pairs) - agree - tie}.")
for c in fix:
    lines.append(f"- **Fix: {c}** ranked {rank[c]} of {len(scored)} (score {cur[c]['awarded']:g}). " + ("A high-scoring clip the owner did not accept as-is." if rank[c] <= len(scored) // 2 else "Consistent with a lower score."))
low_keep = [c for c in keep if rank[c] > len(scored) // 2]
lines.append(f"- Kept clips in the lower half of the ranking: {', '.join(low_keep) or 'none'}.")
def split(r):
    m = ru = mm = rm = 0.0
    for c in r["criteria"]:
        for a in c["aspects"]:
            if a["status"] != "assessed": continue
            if a["method"].startswith("local model"): m += a["awarded"]; mm += a["max"]
            elif not a["method"].startswith("owner"): ru += a["awarded"]; rm += a["max"]
    return m, mm, ru, rm
sp = {c: split(r) for c, r in cur.items()}
m_rng = max(v[0] / v[1] for v in sp.values() if v[1]) - min(v[0] / v[1] for v in sp.values() if v[1]); r_rng = max(v[2] / v[3] for v in sp.values() if v[3]) - min(v[2] / v[3] for v in sp.values() if v[3])
m_mean = sum(v[0] / v[1] for v in sp.values() if v[1]) / len(sp)
lines += ["", "## What separates the clips (measured from this run)", "", f"- Model-judged aspects: mean {m_mean:.0%} of assessed points; spread between best and worst clip {m_rng:.0%} of their maximum.",
          f"- Rule-measured aspects: spread between best and worst clip {r_rng:.0%} of their maximum.", ""]
lines += ["", "## Owner feedback that explains decisions (persisted revision requests)", ""]
for code in sorted(revs):
    lines.append(f"- **{code}**: " + "; ".join(f"\"{i}\" ({s})" for i, s in revs[code]))
lines += ["", "## Interpretation (proposals, not conclusions)", "",
          "- **Defer is not reject.** P05 was deferred while the owner tried four fractional end trims (.23-.3 s); P04 was approved only after a .3 s end trim (v2), having first asked to cut before the picture switches to another speaker. These are polish fixes on clips whose story is sound, so a high score for P05 is not necessarily a disagreement: the score ranks story and clarity, and the owner's deferral concerned how the clip *ends against the picture*, which the rubric cannot see.",
          "- Ending polish is currently only the 5-point `clean_ending` aspect (final-sentence text) and does not look at the advisory `boundary.speech_clipped` flag or at what the picture does at the end. **Possible underweighting of ending and boundary quality.** Proposal for owner review: feed that flag into `clean_ending`. Not applied here.",
          "- The rubric cannot see camera cuts or picture defects (P01 artifact above a head; P04 cut to another speaker). The framing criterion rests on the existing layout measurement only.",
          "- The model judges transcript wording only, and its aspects drive most of the ranking (see the measured spread above) even though they are judgements by a small local model rather than measurements. Proposal for owner review: compare a second model's judgements for agreement before trusting the order, and consider whether these aspects should carry as much weight. Not changed here.",
          "- The owner asked for ambient lofi music (P01, unsupported at that time). That preference is not in the rubric (audio criterion scores safety, not taste).",
          "", "## Missing evidence", "",
          f"- Only {len(keep) + len(fix)} of {len(scored)} clips have a decision; nothing is inferred for the rest.", "- Reasons for approvals were not recorded (empty notes), so explanations above are inferred from revision requests.",
          "- Caption accuracy and spoken-word clarity are unassessed until the owner records a check, so no score here is complete.", "",
          "Material rubric changes would be proposed separately for owner review; the original rubric and this calibration are preserved."]
out.write_text("\n".join(lines) + "\n", encoding="utf-8")
print(out)
