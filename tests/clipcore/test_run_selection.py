import pytest
import json
from pathlib import Path

from clipcore import run_selection as RS
from tests.clipcore.test_llm import FakeHttp, ollama_reply

PACK = Path(__file__).resolve().parents[2] / "skills" / "clip-selection"


def prepared(tmp_path, n=4):
    tmp_path.mkdir(parents=True, exist_ok=True)
    cands = [{"id": i, "start": i * 100.0, "end": i * 100.0 + 40, "duration": 40.0,
              "text": f"Standalone idea number {i}. It has a payoff.", "context_before": [], "context_after": []}
             for i in range(1, n + 1)]
    (tmp_path / "candidates.json").write_text(json.dumps({"min_seconds": 20, "max_seconds": 60,
                                                          "candidates": cands}))
    return tmp_path


def test_call_forwards_settings_and_schema():
    http = FakeHttp([ollama_reply("{}", prompt_tokens=50)])
    call = RS.make_ollama_call("gpt-oss:20b", num_ctx=16384, temperature=0.2, seed=3, think="low",
                               max_output=2048, http=http)
    call("sys", "user", schema={"type": "object"})
    p = http.calls[0]["payload"]
    assert p["options"]["num_ctx"] == 16384 and p["options"]["seed"] == 3 and p["options"]["num_predict"] == 2048
    assert p["think"] == "low" and p["format"] == {"type": "object"}


def test_run_ollama_arm_saves_selection_with_measurements(tmp_path):
    prep = prepared(tmp_path / "ep")
    reply = json.dumps({"picks": [{"id": i, "rank": r + 1, "reason": "r"} for r, i in enumerate([1, 3, 2, 4])]})
    http = FakeHttp([ollama_reply(reply, prompt_tokens=400), {"models": [
        {"name": "gpt-oss:20b", "size": 14_000_000_000, "size_vram": 7_000_000_000, "context_length": 16384}],
    }, {"done": True}])
    out = tmp_path / "out"
    sel = RS.run_ollama_arm("C", "basic", "gpt-oss:20b", prep, k=2, out_dir=out, pack=PACK, episode="ep",
                            num_ctx=16384, http=http, sampler=lambda: {"vram_mib": 5000, "gpu_util": 50,
                            "ram_gb": 20.0, "temp_c": 60, "power_w": 50.0}, monitor_interval_s=0.01)
    saved = json.loads((out / "selection_C.json").read_text())
    assert sel.ok and [p["id"] for p in saved["picks"]] == [1, 3]
    assert saved["measurements"]["ollama_ps"][0]["gpu_fraction"] == 0.5
    assert saved["measurements"]["resources"]["peak_vram_mib"] == 5000
    assert saved["measurements"]["wall_s"] >= 0 and saved["settings"]["model"] == "gpt-oss:20b"
    assert (out / "moments_C.json").exists()
    assert http.calls[-1]["payload"]["keep_alive"] == 0  # model unloaded after the arm


# ---- review fix #3 -------------------------------------------------------------------------------------------------
def test_model_is_unloaded_even_when_the_call_fails(tmp_path):
    import socket
    prep = prepared(tmp_path / "ep")
    http = FakeHttp([socket.timeout("slow"), {"done": True}])        # chat times out, then the unload request
    with pytest.raises(Exception):
        RS.run_ollama_arm("C", "basic", "gpt-oss:20b", prep, k=2, out_dir=tmp_path / "o", pack=PACK, episode="e",
                          num_ctx=16384, http=http, sampler=lambda: {"vram_mib": 1, "gpu_util": 1, "ram_gb": 1,
                                                                    "temp_c": 1, "power_w": 1}, retries=0)
    assert http.calls[-1]["payload"]["keep_alive"] == 0


def test_run_ollama_arm_votes_over_orders_and_records_each_call(tmp_path):
    prep = prepared(tmp_path / "ep", n=6)
    reply = json.dumps({"picks": [{"id": i, "rank": r + 1, "reason": "r"} for r, i in enumerate([1, 2, 3, 4, 5])]})
    http = FakeHttp([ollama_reply(reply, prompt_tokens=400), ollama_reply(reply, prompt_tokens=400),
                     {"models": []}, {"done": True}])
    out = tmp_path / "out"
    sel = RS.run_ollama_arm("C", "basic", "gpt-oss:20b", prep, k=2, out_dir=out, pack=PACK, episode="ep",
                            num_ctx=16384, http=http, orders=("chrono", "reversed"),
                            sampler=lambda: {"vram_mib": 1, "gpu_util": 1, "ram_gb": 1.0, "temp_c": 1, "power_w": 1.0},
                            monitor_interval_s=0.01)
    saved = json.loads((out / "selection_C.json").read_text())
    assert sel.ok and len(saved["calls"]) == 2 and [o["name"] for o in saved["settings"]["orders"]] == ["chrono", "reversed"]
    assert "order_agreement" in saved["settings"]
    # first prompt lists the earliest candidate first; second lists the latest first
    texts = [c["payload"]["messages"][-1]["content"] for c in http.calls[:2]]
    assert texts[0].index("idea number 1.") < texts[0].index("idea number 6.")
    assert texts[1].index("idea number 6.") < texts[1].index("idea number 1.")
