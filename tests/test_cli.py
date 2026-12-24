from pathlib import Path

import pytest

from netcfg.cli import DRIFT, FAILED, OK, main

ROOT = Path(__file__).parents[1]
INVENTORY = ["--inventory", "samples/inventory.yml"]
RUNNING = [*INVENTORY, "--running-dir", "samples/running"]
BASELINE = ["--baseline-dir", "samples/baseline"]


@pytest.fixture(autouse=True)
def in_project_root(monkeypatch):
    monkeypatch.chdir(ROOT)
    monkeypatch.delenv("NETCFG_USERNAME", raising=False)
    monkeypatch.delenv("NETCFG_PASSWORD", raising=False)


def test_backup_saves_each_device_and_keeps_history(tmp_path):
    for _ in range(2):
        assert main(["backup", *RUNNING, "--backup-dir", str(tmp_path)]) == OK
    assert len(list(tmp_path.glob("core1/*.cfg"))) == 2
    saved = next(tmp_path.glob("edge1/*.cfg"))
    assert saved.read_bytes() == (ROOT / "samples/running/edge1.cfg").read_bytes()


def test_one_failing_device_does_not_stop_the_others(tmp_path, capsys):
    running = tmp_path / "running"
    running.mkdir()
    (running / "core1.cfg").write_text("hostname core1\n")  # cut off
    (running / "edge1.cfg").write_text("hostname edge1\nend\n")
    out = tmp_path / "out"
    assert (
        main(["backup", *INVENTORY, "--running-dir", str(running), "--backup-dir", str(out)])
        == FAILED
    )
    assert not (out / "core1").exists()
    assert len(list(out.glob("edge1/*.cfg"))) == 1
    assert "core1: FAILED" in capsys.readouterr().err


def test_drift_is_reported_with_its_own_exit_code(capsys):
    assert main(["drift", *RUNNING, *BASELINE]) == DRIFT
    out = capsys.readouterr().out
    assert "core1: in sync" in out
    assert "edge1: DRIFT" in out
    assert "EXAMPLE-STRING" not in out


def test_no_drift(capsys):
    assert main(["drift", *RUNNING, *BASELINE, "--device", "core1"]) == OK
    assert "edge1" not in capsys.readouterr().out


def test_missing_baseline_is_a_failure_not_a_pass(tmp_path):
    assert main(["drift", *RUNNING, "--baseline-dir", str(tmp_path)]) == FAILED


@pytest.mark.parametrize("args", [["backup", *INVENTORY], ["backup", *RUNNING, "--device", "nope"]])
def test_setup_errors_fail_cleanly(args, tmp_path, capsys):
    assert main([*args, *(["--backup-dir", str(tmp_path)])]) == FAILED
    assert capsys.readouterr().err.startswith("error:")
