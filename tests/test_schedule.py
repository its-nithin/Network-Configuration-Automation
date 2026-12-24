"""Run the scheduled check with stand-ins for uv and Docker, so no device is contacted."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the schedule runs in Ubuntu")


@pytest.fixture
def run(tmp_path):
    """Run the check. The stand-in for uv logs each call, and Docker has no containers."""

    def script(path: Path, body: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)

    script(tmp_path / ".local/bin/uv", f'echo "$*" >> "{tmp_path}/calls"')

    def go(docker: str, **settings: str) -> tuple[subprocess.CompletedProcess, list[str]]:
        script(tmp_path / "bin/docker", docker)
        env = {k: v for k, v in os.environ.items() if not k.startswith("NETCFG_")}
        env |= {
            "HOME": str(tmp_path),
            "PATH": f"{tmp_path}/bin:{os.environ['PATH']}",
            "NETCFG_RECHECK_SECONDS": "0",
        }
        result = subprocess.run(
            ["bash", str(ROOT / "scripts/scheduled-check.sh")],
            env=env | settings,
            capture_output=True,
            text=True,
            timeout=60,
        )
        calls = tmp_path / "calls"
        return result, calls.read_text().splitlines() if calls.exists() else []

    return go


def test_real_devices_are_checked_without_docker(run):
    result, calls = run(docker="exit 1")
    assert result.returncode == 0, result.stdout
    assert [call.split()[-1] for call in calls] == ["backup", "drift", "compliance"]


def test_check_is_skipped_while_the_lab_is_off(run):
    result, calls = run(docker="exit 0", NETCFG_LAB="netcfg")
    assert result.returncode == 0
    assert "the lab is not running" in result.stdout
    assert calls == []


def test_check_runs_while_the_lab_is_on(run):
    _, calls = run(docker="echo 0123456789ab", NETCFG_LAB="netcfg")
    assert len(calls) == 3
