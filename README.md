# Network Configuration Automation

Backs up network device configurations and detects drift from an approved baseline.
Compliance checks, Jinja2 templates and staged deployment with rollback are planned.

| Capability | Status |
|---|---|
| Read devices from one inventory shared with Ansible | Working |
| Back up running configurations (Netmiko) | Working offline, not yet run on a real device |
| Detect drift, with secrets hidden in the output | Working offline, not yet run on a real device |
| Ansible pre-change check | Syntax checked, not yet run on a real device |
| Compliance, templates, staged deployment, rollback | Planned, see [the roadmap](docs/ROADMAP.md) |

The reasoning behind the main choices is in [the design](docs/DESIGN.md).

## Try it without any devices

Needs [uv](https://docs.astral.sh/uv/). Run in PowerShell from this folder:

```powershell
uv sync
uv run pytest
uv run netcfg drift --inventory samples/inventory.yml --running-dir samples/running --baseline-dir samples/baseline
```

The samples contain deliberate drift on `edge1`: a changed NTP server, a new SNMP
community and a disabled SSH timeout.

## Commands

| Command | What it does |
|---|---|
| `netcfg inventory` | List devices |
| `netcfg backup` | Save each running config to `backups/<device>/<UTC time>.cfg` |
| `netcfg drift` | Compare running configs with `baselines/<device>.cfg` |

Add `--device NAME` to limit the run, or `--running-dir DIR` to read files instead of SSH.

Exit codes: 0 success, 1 a device failed, 2 wrong usage, 3 drift found.

## Use it with real devices

1. Put your devices in `inventory/hosts.yml`.
2. Copy `.env.example` to `.env` and fill it in.
3. Connect to each device once with `ssh` and verify its host key, so it is in `known_hosts`.
4. Run `uv run --env-file .env netcfg backup`.
5. Review a backup, then copy it to `baselines/<device>.cfg` to approve it.

`.env`, `backups/` and `baselines/` are ignored by git because they hold secrets.
Hiding secrets in drift output is best effort, so check output before sharing it.

## Lab and Ansible (Ubuntu in WSL)

Ansible cannot run on Windows itself. [The lab setup](docs/LAB.md) installs it inside Ubuntu,
builds two virtual Arista switches, and runs everything against them.

## Layout

```
inventory/hosts.yml   devices, read by both Python and Ansible
src/netcfg/           Python package
ansible/              Ansible settings and playbooks
lab/                  two virtual Arista switches
samples/              made-up devices and configs for the offline demo and tests
tests/                run with: uv run pytest
docs/                 design, lab setup and roadmap
```
