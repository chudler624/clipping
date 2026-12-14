"""Request validation for the engine adapter (no engine, no media)."""
import copy
import pytest
from engine_adapter import contract as K

GOOD = {
    "contract": "engine-adapter/1", "command": "render-version", "request_id": "job-0001",
    "profile": "serhant-v35", "preset": "serhant-v4", "out_dir": None,
    "spec": {"start_k": 715, "end_k": 725, "payoff_k": 720, "headline": "Regret what you did", "emphasis": ["regret"]},
}


@pytest.fixture
def req(tmp_path):
    r = copy.deepcopy(GOOD)
    r["out_dir"] = str(tmp_path / "versions" / "ver_a")
    (tmp_path / "versions").mkdir()
    return r, tmp_path


def test_valid_request_passes(req):
    r, root = req
    out = K.validate_render_request(r, storage_root=root)
    assert out["spec"]["start_k"] == 715 and out["out_dir"].name == "ver_a"


@pytest.mark.parametrize("mutate,code", [
    (lambda r: r.update(contract="engine-adapter/2"), "contract_version"),
    (lambda r: r.update(command="render"), "command"),
    (lambda r: r.update(profile="other"), "unknown_profile"),
    (lambda r: r.update(preset="../../evil.yaml"), "unknown_preset"),
    (lambda r: r.update(request_id="a b;rm"), "request_id"),
    (lambda r: r.update(surprise=1), "unknown_field"),
    (lambda r: r["spec"].update(start_k="715"), "spec_type"),
    (lambda r: r["spec"].update(end_k=700), "spec_range"),
    (lambda r: r["spec"].update(headline=""), "headline"),
    (lambda r: r["spec"].update(headline="x" * 200), "headline"),
    (lambda r: r["spec"].update(headline="a\nb"), "headline"),
    (lambda r: r["spec"].update(emphasis=["x"] * 20), "emphasis"),
    (lambda r: r["spec"].update(headline_layout={"x": 1}), "unsupported_spec_field"),
    (lambda r: r["spec"].update(shell="rm -rf /"), "unknown_field"),
])
def test_invalid_requests_are_rejected_with_a_code(req, mutate, code):
    r, root = req
    mutate(r)
    with pytest.raises(K.ContractError) as e:
        K.validate_render_request(r, storage_root=root)
    assert e.value.code == code


def test_out_dir_must_be_inside_the_storage_root(req, tmp_path_factory):
    r, root = req
    r["out_dir"] = str(tmp_path_factory.mktemp("elsewhere") / "ver")
    with pytest.raises(K.ContractError) as e:
        K.validate_render_request(r, storage_root=root)
    assert e.value.code == "out_dir_outside_storage"


def test_out_dir_traversal_is_rejected(req):
    r, root = req
    r["out_dir"] = str(root / "versions" / ".." / ".." / "x")
    with pytest.raises(K.ContractError) as e:
        K.validate_render_request(r, storage_root=root)
    assert e.value.code == "out_dir_outside_storage"


def test_existing_out_dir_is_never_reused(req):
    r, root = req
    (root / "versions" / "ver_a").mkdir()
    with pytest.raises(K.ContractError) as e:
        K.validate_render_request(r, storage_root=root)
    assert e.value.code == "out_dir_exists"


def test_out_dir_cannot_be_a_protected_production_path(req):
    r, root = req
    r["out_dir"] = str(K.PROJECT_ROOT / "runs" / "v35" / "prod" / "render" / "P05_new")
    with pytest.raises(K.ContractError) as e:
        K.validate_render_request(r, storage_root=K.PROJECT_ROOT / "runs")
    assert e.value.code == "out_dir_protected"


def test_verify_request_validation(tmp_path):
    ok = {"contract": "engine-adapter/1", "command": "verify-version", "request_id": "v-1", "profile": "serhant-v35",
          "mp4": str(tmp_path / "a.mp4"), "engine_dir": str(tmp_path), "out_file": str(tmp_path / "out" / "verification.json"),
          "expected": {"duration_s": 39.0, "headline": "H", "first_line": "My brother", "start_k": 1, "end_k": 2},
          "prefs": {"owner_duration_s": [30, 45], "campaign_duration_s": None}}
    (tmp_path / "out").mkdir()
    out = K.validate_verify_request(ok, storage_root=tmp_path)
    assert out["out_file"].name == "verification.json"
    bad = dict(ok, out_file=str(K.PROJECT_ROOT / "runs" / "v35" / "x.json"))
    with pytest.raises(K.ContractError):
        K.validate_verify_request(bad, storage_root=tmp_path)


def test_fine_trims_caption_fixes_and_style_are_accepted_and_normalised(req):
    r, root = req
    r["spec"].update(trim_end_s=0.2667, trim_start_s=-0.1, caption_fixes=[{"from": "Sloan", "to": "Slone"}], style={"caption_y": -2, "headline_size": 1})
    out = K.validate_render_request(r, storage_root=root)["spec"]
    assert out["trim_end_s"] == 0.2667 and out["trim_start_s"] == -0.1 and out["caption_fixes"] == [{"from": "Sloan", "to": "Slone"}] and out["style"] == {"caption_y": -2, "headline_size": 1}


@pytest.mark.parametrize("field,value", [
    ("trim_end_s", "0.25"), ("trim_end_s", 999.0), ("trim_start_s", True), ("caption_fixes", [{"from": "a"}]), ("caption_fixes", [{"from": "a", "to": "b\n"}]),
    ("caption_fixes", [{"from": "a", "to": "b", "x": 1}]), ("caption_fixes", "Sloan->Slone"), ("style", {"caption_y": 9}), ("style", {"font": 1}), ("style", {"caption_y": 1.5}),
])
def test_bad_fine_trim_caption_or_style_values_are_rejected(req, field, value):
    r, root = req
    r["spec"][field] = value
    with pytest.raises(K.ContractError):
        K.validate_render_request(r, storage_root=root)
