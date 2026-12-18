"""Plan patches: the only way a critic or an owner revision changes an editorial plan.

Every op names its target; apply() returns the new plan plus a diff, and refuses (raises) if anything it was not asked to touch
changed: music, captions, the headline and unrelated decisions are byte-identical after a patch unless an op targets them.

Ops:
  remove_decision {id}                         set_param {id, key (dotted, e.g. doc.title), value}
  replace_asset {id, photo, asset_level, relevance, [item]}    retime {id, [from], [to], [lead], [lag]}
  set_technique {id, technique}                add_decision {decision}
  set_music {key, value} | remove_music {}     set_style {key (dotted), value}
  set_framing {at, zoom, [target_y]} | remove_framing {at}
  replace_sfx {id, index, file, [gain_db]} | remove_sfx {id, index} | add_sfx {id, sfx}
"""
from __future__ import annotations

import copy
import hashlib
import json

PROTECTED = ("audio", "style", "campaign", "source", "edl", "framing", "limits", "layout", "flashes")


def _canon(x) -> str:
    return json.dumps(x, sort_keys=True, ensure_ascii=False)


def _dec(plan: dict, did: str) -> dict:
    for d in plan["decisions"]:
        if d["id"] == did:
            return d
    raise KeyError(f"no decision {did}")


def _set_dotted(obj: dict, key: str, value) -> None:
    parts = key.split(".")
    for p in parts[:-1]:
        obj = obj.setdefault(p, {})
    if value is None:
        obj.pop(parts[-1], None)
    else:
        obj[parts[-1]] = value


def apply(plan: dict, ops: list[dict]) -> tuple[dict, dict]:
    new = copy.deepcopy(plan)
    for k in [k for k in new if k.startswith("_")]:
        new.pop(k)
    for d in new["decisions"]:
        for k in [k for k in d if k.startswith("_")]:
            d.pop(k)
    touched_ids, touched_top = set(), set()
    for op in ops:
        o = op["op"]
        if o == "remove_decision":
            _dec(new, op["id"])
            new["decisions"] = [d for d in new["decisions"] if d["id"] != op["id"]]
            touched_ids.add(op["id"])
        elif o == "set_param":
            _set_dotted(_dec(new, op["id"]).setdefault("params", {}), op["key"], op.get("value"))
            touched_ids.add(op["id"])
        elif o == "replace_asset":
            d = _dec(new, op["id"])
            tgt = d["params"]["items"][op["item"]] if op.get("item") is not None else d["params"]
            tgt["photo"] = op["photo"]
            for k in ("asset_level", "relevance"):
                if k in op:
                    d[k] = op[k]
            for k in ("label", "doc"):
                if k in op:
                    if op[k] is None:
                        tgt.pop(k, None)
                    else:
                        tgt[k] = op[k]
            touched_ids.add(op["id"])
        elif o == "retime":
            d = _dec(new, op["id"])
            for k in ("from", "to", "lead", "lag"):
                if k in op:
                    d[k] = op[k]
            touched_ids.add(op["id"])
        elif o == "set_technique":
            _dec(new, op["id"])["technique"] = op["technique"]
            touched_ids.add(op["id"])
        elif o == "add_decision":
            if any(d["id"] == op["decision"]["id"] for d in new["decisions"]):
                raise ValueError(f"decision id {op['decision']['id']} exists")
            new["decisions"].append(op["decision"])
            touched_ids.add(op["decision"]["id"])
        elif o == "set_music":
            m = new.setdefault("audio", {}).get("music")
            if not m:
                raise ValueError("no music in this plan to adjust")
            m[op["key"]] = op["value"]
            touched_top.add("audio")
        elif o == "remove_music":
            new.setdefault("audio", {})["music"] = None
            touched_top.add("audio")
        elif o == "set_style":
            _set_dotted(new.setdefault("style", {}), op["key"], op["value"])
            touched_top.add("style")
        elif o == "set_framing":
            fr = [f for f in new.get("framing", []) if f["at"] != op["at"]]
            fr.append({k: op[k] for k in ("at", "zoom", "target_y", "why") if k in op})
            new["framing"] = fr
            touched_top.add("framing")
        elif o == "remove_framing":
            new["framing"] = [f for f in new.get("framing", []) if f["at"] != op["at"]]
            touched_top.add("framing")
        elif o in ("replace_sfx", "remove_sfx", "add_sfx"):
            d = _dec(new, op["id"])
            sx = d.setdefault("sfx", [])
            if o == "add_sfx":
                sx.append(op["sfx"])
            elif o == "remove_sfx":
                sx.pop(op["index"])
            else:
                sx[op["index"]] = {**sx[op["index"]], "file": op["file"], **({"gain_db": op["gain_db"]} if "gain_db" in op else {})}
            touched_ids.add(op["id"])
        elif o == "set_headline":
            hp = [d for d in new["decisions"] if d["technique"] in ("hook_pill", "kinetic")]
            if not hp:
                raise ValueError("no headline decision")
            for k, v in op.items():
                if k in ("text", "y", "size"):
                    hp[0].setdefault("params", {})[k] = v
            touched_ids.add(hp[0]["id"])
        else:
            raise ValueError(f"unknown op {o}")
    # integrity: everything not targeted is byte-identical
    old_by = {d["id"]: _canon({k: v for k, v in d.items() if not k.startswith("_")}) for d in plan["decisions"]}
    new_by = {d["id"]: _canon(d) for d in new["decisions"]}
    for did, c in old_by.items():
        if did not in touched_ids and new_by.get(did) != c:
            raise AssertionError(f"untargeted decision {did} changed")
    for k in PROTECTED:
        if k not in touched_top and _canon(plan.get(k)) != _canon(new.get(k)):
            raise AssertionError(f"untargeted part '{k}' changed")
    diff = {"changed_decisions": sorted(i for i in touched_ids if i in old_by and i in new_by),
            "removed_decisions": sorted(i for i in old_by if i not in new_by),
            "added_decisions": sorted(i for i in new_by if i not in old_by),
            "changed_parts": sorted(touched_top),
            "unchanged_decisions": sorted(i for i in old_by if i not in touched_ids),
            "music_unchanged": _canon((plan.get("audio") or {}).get("music")) == _canon((new.get("audio") or {}).get("music")),
            "music_present": bool((new.get("audio") or {}).get("music")),
            "plan_sha256": hashlib.sha256(_canon(new).encode()).hexdigest()}
    return new, diff
