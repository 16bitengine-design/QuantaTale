import json
import shutil
import sys
from pathlib import Path

from factflow.cli import main

FIXTURE = Path(__file__).parent / "fixtures" / "ladder_demo.json"


def run(monkeypatch, *argv):
    monkeypatch.setattr(sys, "argv", ["quantatale", *argv])
    return main()


def test_script_check_reports_valid_script_and_writes_skeleton(monkeypatch, tmp_path, capsys):
    out = tmp_path / "skeleton.json"
    assert run(monkeypatch, "script-check", str(FIXTURE), "--spec-out", str(out)) == 0
    assert "Script is valid" in capsys.readouterr().out
    skeleton = json.loads(out.read_text())
    assert skeleton["beats"][0]["role"] == "hook" and skeleton["narration"]


def test_script_check_fails_with_actionable_errors(monkeypatch, tmp_path, capsys):
    bad = json.loads(FIXTURE.read_text())
    bad["rungs"][0]["fix"] = "You rub the paper with wax."
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(bad))
    assert run(monkeypatch, "script-check", str(path)) == 1
    assert "should start with 'So'" in capsys.readouterr().err
    assert run(monkeypatch, "script-check", str(tmp_path / "missing.json")) == 1


def test_language_report_still_runs_without_a_word_limit(monkeypatch, tmp_path, capsys):
    (tmp_path / "a.json").write_text(json.dumps({"narration": "Why is it so? " + "Each idea builds on the last. " * 200}))
    assert run(monkeypatch, "language-report", "--specs-dir", str(tmp_path)) == 0
    assert "too many ideas" not in capsys.readouterr().out
