"""命令 1 和命令 2 遇到坏文件时的提示（SPEC-002 A6、B5）。不需要真实 demo。"""

import subprocess
import sys
from pathlib import Path

import pytest

from analysis.measure import REPORT_NAME, measure_folder

BACKEND = Path(__file__).resolve().parents[1]


def run_parse(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "analysis.parse", *args], cwd=BACKEND, capture_output=True, text=True, timeout=120
    )


@pytest.fixture
def bad_files(tmp_path):
    d = tmp_path / "bad"
    d.mkdir()
    (d / "notes.dem").write_text("这不是 demo", encoding="utf-8")
    (d / "empty.dem").write_bytes(b"")
    (d / "broken.dem").write_bytes(b"PBDEMS2\x00" + b"\x01\x02garbage" * 50)
    (d / "folder.dem").mkdir()
    return d


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("missing.dem", "文件不存在"),
        ("notes.dem", "不是 CS2 demo"),
        ("empty.dem", "文件是空的"),
        ("broken.dem", "文件损坏"),
        ("folder.dem", "不是文件"),
    ],
)
def test_bad_input_shows_one_reason_and_leaves_no_output(bad_files, tmp_path, name, reason):
    out = tmp_path / "results" / "matches" / "x"
    proc = run_parse(str(bad_files / name), str(out))
    assert proc.returncode == 1
    lines = proc.stderr.strip().splitlines()
    assert len(lines) == 1 and reason in lines[0], proc.stderr
    assert "Traceback" not in proc.stderr
    assert not out.exists()
    # 也没有留下临时目录
    parent = out.parent
    assert not parent.exists() or list(parent.iterdir()) == []


def test_failed_parse_keeps_existing_output_untouched(bad_files, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "meta.json").write_text("{}", encoding="utf-8")
    proc = run_parse(str(bad_files / "broken.dem"), str(out))
    assert proc.returncode == 1
    assert (out / "meta.json").read_text(encoding="utf-8") == "{}"


def test_batch_marks_bad_files_failed_with_reasons(bad_files, tmp_path):
    results, report = measure_folder(bad_files, tmp_path / "results", progress=lambda s: None)
    by_name = {r.file: r for r in results}
    # 文件夹虽然叫 folder.dem，但不是文件，不算
    assert set(by_name) == {"notes.dem", "empty.dem", "broken.dem"}
    assert all(not r.ok for r in results)
    assert "不是 CS2 demo" in by_name["notes.dem"].error
    assert "文件损坏" in by_name["broken.dem"].error
    text = report.read_text(encoding="utf-8")
    assert report.name == REPORT_NAME
    assert "失败：文件损坏" in text and "失败：不是 CS2 demo" in text
    assert not (tmp_path / "results" / "matches" / "broken").exists()


def test_batch_needs_an_existing_folder(tmp_path):
    proc = subprocess.run(
        [sys.executable, "-m", "analysis.measure", str(tmp_path / "nope"), str(tmp_path / "out")],
        cwd=BACKEND, capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 1 and "demo 文件夹不存在" in proc.stderr
