import sys, json
sys.path.insert(0, ".")
from pathlib import Path
from backend import story_verify as V
parent = Path("C:/dev/clipping-biz/runs/v35/prod/render/P03/final/P03_01_20m-watched-our-la-property-tour.mp4")
old = Path("data/versions/ver_57019c0a02/clip.mp4")      # old v2: chip at the old middle position (covered his mouth, per the owner's review)
eds = [{"edit_id": "e1", "technique_id": "stat_chip", "start_s": 2.8, "end_s": 5.4}]
for name, child in (("old v2 (owner: covers the mouth)", old), ("new", Path("data-rehearsal-2/versions/ver_1854056b64/clip.mp4"))):
    r = V.verify_edits(parent, child, eds, 36.33)
    e = r["edits"][0]; print(name, e["verified"], e.get("max_share_on_face"), e["changed_inside"], e["reason"])
