"""tools/check_dist.py, which checks a build's wheel before it's published:
run against wheels made here, a complete one and broken ones."""

import importlib.util
import zipfile
from pathlib import Path

_TOOL = Path(__file__).resolve().parents[1] / "tools" / "check_dist.py"
_spec = importlib.util.spec_from_file_location("check_dist", _TOOL)
check_dist = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_dist)

COMPLETE = [
    "sifti/__init__.py",
    "sifti/dash.py",
    "sifti/sifti.css",
    "sifti/sifti.js",
    "sifti/locales/es.json",
    "sifti/locales/ja.json",
    "sifti/locales/zh-Hans.json",
    "sifti/locales/zh-Hant.json",
    "sifti/geodata/countries.geojson",
    "sifti/geodata/countries-coarse.geojson",
    "sifti-0.16.0.dist-info/METADATA",
    "sifti-0.16.0.dist-info/licenses/LICENSE",
    "sifti-0.16.0.dist-info/licenses/NOTICE",
]


def built(folder, names):
    """A dist folder with a wheel holding `names`, and a source archive."""
    with zipfile.ZipFile(folder / "sifti-0.16.0-py3-none-any.whl", "w") as wheel:
        for name in names:
            wheel.writestr(name, "")
    (folder / "sifti-0.16.0.tar.gz").write_bytes(b"")
    return folder


def test_a_complete_build_passes(tmp_path):
    assert check_dist.check(built(tmp_path, COMPLETE)) == []
    assert check_dist.main([str(tmp_path)]) == 0


def test_missing_files_and_stray_ones_are_named(tmp_path):
    names = [
        name
        for name in COMPLETE
        if name not in ("sifti/locales/ja.json", "sifti/sifti.js")
    ]
    names += ["tests/test_dash.py", "sifti/__pycache__/dash.cpython-312.pyc"]
    problems = check_dist.check(built(tmp_path, names))
    text = "\n".join(problems)
    assert "sifti/locales/*.json: 3 found, 4 needed" in text
    assert "sifti/sifti.js: 0 found, 1 needed" in text
    assert "tests/test_dash.py: shouldn't be in the wheel" in text
    assert "__pycache__" in text
    assert check_dist.main([str(tmp_path)]) == 1


def test_a_folder_without_a_build_says_so(tmp_path):
    problems = check_dist.check(tmp_path)
    assert problems == [
        f"0 wheels in {tmp_path}, expected 1",
        f"0 source archives in {tmp_path}, expected 1",
    ]
