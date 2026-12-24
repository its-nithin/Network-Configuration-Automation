import io
import json
from pathlib import Path

import pytest

from netcfg.cli import FAILED, FINDINGS, OK, main

ROOT = Path(__file__).parents[1]
INVENTORY = ["--inventory", "samples/inventory.yml"]
RUNNING = [*INVENTORY, "--running-dir", "samples/running"]
DEVICES = [*INVENTORY, "--devices-dir", "samples/devices"]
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
    assert main(["drift", *RUNNING, *BASELINE]) == FINDINGS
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


def test_compliance_text_report(capsys):
    assert main(["compliance", *RUNNING]) == FINDINGS
    out = capsys.readouterr().out
    assert "core1: compliant" in out
    assert "edge1: 3 of 10 rules failed" in out
    assert "EXAMPLE-STRING" not in out


def test_compliance_json_report(capsys):
    assert main(["compliance", *RUNNING, "--format", "json"]) == FINDINGS
    core1, edge1 = json.loads(capsys.readouterr().out)["devices"]
    assert (core1["status"], core1["violations"]) == ("compliant", [])
    assert edge1["status"] == "non_compliant"
    assert {v["id"] for v in edge1["violations"]} == {"SNMP-01", "SSH-01", "NTP-01"}


def test_compliant_device_exits_with_zero():
    assert main(["compliance", *RUNNING, "--device", "core1"]) == OK


def test_unreadable_device_is_an_error_in_the_json_report(tmp_path, capsys):
    (tmp_path / "core1.cfg").write_text((ROOT / "samples/running/core1.cfg").read_text())
    args = ["compliance", *INVENTORY, "--running-dir", str(tmp_path), "--format", "json"]
    assert main(args) == FAILED
    core1, edge1 = json.loads(capsys.readouterr().out)["devices"]
    assert core1["status"] == "compliant"
    assert edge1["status"] == "error" and "edge1.cfg" in edge1["error"]


def test_bad_policy_fails_cleanly(tmp_path, capsys):
    assert main(["compliance", *RUNNING, "--policy", str(tmp_path / "nope.yml")]) == FAILED
    assert capsys.readouterr().err.startswith("error:")


def test_render_writes_files_that_the_other_commands_accept(tmp_path, monkeypatch):
    monkeypatch.setenv("NETCFG_ADMIN_SECRET_HASH", "$6$examplesalt$" + "x" * 86)
    for _ in range(2):  # a second run replaces the first
        assert main(["render", *DEVICES, "--output-dir", str(tmp_path)]) == OK
    assert sorted(p.name for p in tmp_path.iterdir()) == ["core1.cfg", "edge1.cfg"]
    assert main(["compliance", *INVENTORY, "--running-dir", str(tmp_path)]) == OK


def test_render_writes_nothing_when_any_device_fails(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("NETCFG_ADMIN_SECRET_HASH", raising=False)
    out = tmp_path / "out"
    assert main(["render", *DEVICES, "--output-dir", str(out)]) == FAILED
    assert not out.exists()
    assert "core1: FAILED" in capsys.readouterr().err


def test_render_preview_prints_and_writes_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("NETCFG_ADMIN_SECRET_HASH", raising=False)
    out = tmp_path / "out"
    assert main(["render", *DEVICES, "--preview", "--output-dir", str(out)]) == OK
    assert "hostname edge1" in capsys.readouterr().out
    assert not out.exists()


def test_approve_makes_the_running_config_the_new_baseline(tmp_path, capsys):
    baseline = ["--baseline-dir", str(tmp_path)]
    (tmp_path / "edge1.cfg").write_text("hostname old\nend\n")
    assert main(["approve", *RUNNING, *baseline, "--device", "edge1"]) == OK
    assert main(["drift", *RUNNING, *baseline, "--device", "edge1"]) == OK
    assert not (tmp_path / "core1.cfg").exists()


def test_approve_needs_named_devices(tmp_path, capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["approve", *RUNNING, "--baseline-dir", str(tmp_path)])
    assert exit_info.value.code == 2
    assert "--device" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def test_redact_filters_standard_input(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO("+enable secret 5 HIDE\n+hostname a\n"))
    assert main(["redact"]) == OK
    assert capsys.readouterr().out == "+enable secret <redacted>\n+hostname a\n"


def test_erased_lists_what_a_deployment_would_remove(tmp_path, monkeypatch, capsys):
    candidate = tmp_path / "edge1.cfg"
    candidate.write_text("hostname edge1\nend\n")
    monkeypatch.setattr("sys.stdin", io.StringIO("-vlan 77\n-hostname old\n"))
    assert main(["erased", "--candidate", str(candidate)]) == FINDINGS
    assert capsys.readouterr().out == "vlan 77\nhostname old\n"


def test_erased_with_nothing_to_report(tmp_path, monkeypatch, capsys):
    candidate = tmp_path / "edge1.cfg"
    candidate.write_text("hostname edge1\nend\n")
    monkeypatch.setattr("sys.stdin", io.StringIO("+hostname edge1\n"))
    assert main(["erased", "--candidate", str(candidate)]) == OK
    assert capsys.readouterr().out == ""


def test_erased_without_a_readable_candidate_fails(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO("-vlan 77\n"))
    assert main(["erased", "--candidate", str(tmp_path / "nope.cfg")]) == FAILED
    assert capsys.readouterr().err.startswith("error:")
