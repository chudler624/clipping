import json
import sys
import types

import pytest

from tools import clipper as launcher


@pytest.fixture
def fake_module():
    pkg = types.ModuleType("fakeclip")
    mod = types.ModuleType("fakeclip.render")
    mod.LOUDNESS_TARGET = -16
    pkg.render = mod
    sys.modules["fakeclip"], sys.modules["fakeclip.render"] = pkg, mod
    yield mod
    del sys.modules["fakeclip"], sys.modules["fakeclip.render"]


def test_apply_overrides_sets_module_constants(fake_module):
    applied = launcher.apply_overrides({"fakeclip.render.LOUDNESS_TARGET": -14})
    assert fake_module.LOUDNESS_TARGET == -14 and applied == {"fakeclip.render.LOUDNESS_TARGET": (-16, -14)}


def test_apply_overrides_refuses_unknown_attribute_so_upstream_renames_fail_loudly(fake_module):
    with pytest.raises(launcher.OverrideError, match="NOT_THERE"):
        launcher.apply_overrides({"fakeclip.render.NOT_THERE": 1})


def test_apply_overrides_refuses_unknown_module():
    with pytest.raises(launcher.OverrideError, match="no_such_pkg"):
        launcher.apply_overrides({"no_such_pkg.mod.X": 1})


def test_load_overrides_reads_json_file_and_missing_file_is_empty(tmp_path):
    p = tmp_path / "o.json"
    p.write_text(json.dumps({"a.b.C": 1}))
    assert launcher.load_overrides(p) == {"a.b.C": 1}
    assert launcher.load_overrides(tmp_path / "nope.json") == {}


def test_cuda_dll_dirs_lists_nvidia_bin_folders(tmp_path):
    (tmp_path / "nvidia" / "cublas" / "bin").mkdir(parents=True)
    (tmp_path / "nvidia" / "cudnn" / "bin").mkdir(parents=True)
    (tmp_path / "nvidia" / "cudnn" / "lib").mkdir(parents=True)
    dirs = launcher.cuda_dll_dirs(tmp_path)
    assert len(dirs) == 2 and all(d.endswith("bin") for d in dirs)
