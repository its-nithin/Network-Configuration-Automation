# Network Configuration Automation

Finds unapproved changes and security problems in network device configurations, and deploys new
ones safely: a change that fails its checks undoes itself.

- **Back up** every running configuration over SSH.
- **Detect drift** from an approved baseline, with secrets hidden in the output.
- **Check** configurations against ten security rules.
- **Generate** configurations from Jinja2 templates.
- **Deploy in stages**, with checks before and after, and automatic rollback.
- **Run daily**, with a Windows notification when something is wrong.

Built with Python, Netmiko, Ansible and Jinja2. Tested on four virtual Arista switches
(cEOS 4.36.4M), not on physical hardware.

## How it fits together

```mermaid
flowchart TB
    repo["<b>Kept in git</b><br/>inventory, device settings,<br/>templates, security rules"]
    daily["<b>Daily check</b><br/>scheduled in Ubuntu"]
    alert["Windows notification<br/>if something is wrong"]
    deploy["<b>deploy.yml</b> (Ansible)<br/>deploy, validate, roll back"]
    netcfg["<b>netcfg</b> (Python, Netmiko)<br/>back up, compare,<br/>check, generate"]
    private[("Backups and baselines<br/>never in git")]
    switches["Switches"]

    daily --> alert
    daily --> netcfg
    repo --> netcfg
    repo --> deploy
    deploy -->|"uses"| netcfg
    netcfg <--> private
    netcfg -->|"reads"| switches
    deploy --->|"changes"| switches
```

Only Ansible changes a switch. Python only reads.

A deployment works like this:

1. **Check first.** Refuse a device that has unapproved changes, or a new configuration that breaks a
   security rule. Then take a backup.
2. **Commit with a timer.** The switch goes back to its old configuration by itself unless the change
   is confirmed in time.
3. **Log in again and validate.** Interfaces, ports, neighbors and pings must be as good as before.
4. **Confirm, or roll back.** A failure also stops the rollout before the next batch.

This works even when a change locks Ansible out, because the switch does the rollback.
[The design](docs/DESIGN.md) explains this and the other choices.

## Results

Measured on the lab switches on 2026-12-24. Times cover the whole run, including all checks.

| What | Time | Runs |
|---|---|---|
| Back up, compare or check all four switches | 2.1 to 2.4 s each | 9 |
| Deploy a change to one switch | 21 to 25 s | 5 |
| Deploy a change to all four, in three batches | 68 to 71 s | 2 |
| Broken, removed or shut link: detect it, roll back and verify | 43 to 49 s | 4 |
| Locked out by a wrong password: recover and verify, with a 60 s timer | 84 s | 1 |

What happened when a rollout to all four switches went wrong:

| Failure | First switch | The other three |
|---|---|---|
| Wrong password for every switch | Locked out, reverted by itself | Never touched |
| Wrong link address on the first switch | Rolled back | Never touched |

After each rollback, the running configuration was identical to the one before.
[The roadmap](docs/ROADMAP.md) lists every failure tested.

**Limits:** validation does not compare routes or VLAN membership, because the lab has neither.
Switches that already succeeded keep the change when a later one fails.

## Try it without any devices

Needs [uv](https://docs.astral.sh/uv/) and git. Works in PowerShell and in Linux shells:

```powershell
git clone https://github.com/its-nithin/Network-Configuration-Automation.git
cd Network-Configuration-Automation
uv sync
uv run pytest
uv run netcfg drift --inventory samples/inventory.yml --running-dir samples/running --baseline-dir samples/baseline
uv run netcfg compliance --inventory samples/inventory.yml --running-dir samples/running
uv run netcfg render --inventory samples/inventory.yml --devices-dir samples/devices --preview
```

The samples contain deliberate drift on `edge1`: a changed NTP server, a new SNMP
community and a disabled SSH timeout. The compliance check reports the same three as rule
violations, while `core1` passes every rule.

## Run the full lab

[The lab setup](docs/LAB.md) builds the four switches in Ubuntu (WSL) and walks through every
feature. [The demo](docs/DEMO.md) then shows an unapproved change being caught, and a lockout that
undoes itself, in one command. Ansible needs Ubuntu, because it cannot run on Windows itself.

## Commands

| Command | What it does |
|---|---|
| `netcfg inventory` | List devices |
| `netcfg backup` | Save each running config to `backups/<device>/<UTC time>.cfg` |
| `netcfg drift` | Compare running configs with `baselines/<device>.cfg` |
| `netcfg approve --device NAME` | Make the running config the new baseline |
| `netcfg compliance` | Check running configs against `policies/baseline.yml` |
| `netcfg render` | Generate `rendered/<device>.cfg` from `devices/` and `templates/` |

`netcfg redact` and `netcfg erased` are helpers for the deployment playbook.

Add `--device NAME` to limit the run, or `--running-dir DIR` to read files instead of SSH.

`netcfg compliance --format json` prints a report other tools can read.

Exit codes: 0 success, 1 a device failed, 2 wrong usage, 3 drift, rule violations or erased
settings found.

## Change a configuration

1. Edit `devices/common.yml` for every device, or `devices/<device>.yml` for one.
2. Look at the result with `uv run netcfg render --preview`. It hides secrets and writes nothing.
3. Set `NETCFG_ADMIN_SECRET_HASH` in `.env` as described in `.env.example`.
4. In Ubuntu, preview the deployment. Nothing is applied:
   `uv run --env-file .env ansible-playbook ansible/playbooks/deploy.yml -e target=edge1`
5. Add `-e apply=true` to deploy. Use `-e target=eos` for every device: one first, then two, then
   the rest. If a failure stops the rollout, fix the cause and run it again to finish.

If the change takes a link out of use on purpose, name it with `-e expect_down=Ethernet3`. Otherwise
validation treats the missing link as a failure and rolls back. Every address under `peers` in the
inventory must answer before a deployment, so remove the peer of a retired link first, and add the
peer of a new link after deploying it.

Host names and management addresses come from the inventory, so they are set in one place only.
A missing value, a misspelled key or a missing secret stops the run before anything is written.

## Use it with real devices

1. Put your devices in `inventory/hosts.yml`.
2. Copy `.env.example` to `.env` and fill it in.
3. Connect to each device once with `ssh` and verify its host key, so it is in `known_hosts`.
4. Run `uv run --env-file .env netcfg backup`.
5. Review a backup, then copy it to `baselines/<device>.cfg` to approve it.
6. For the daily check, run `bash scripts/install-schedule.sh` in Ubuntu.

**Before you deploy to a switch that is already in use:** a deployment replaces the whole
configuration. The template covers users, logging, time servers, routed interfaces and SSH. VLANs,
routing, access lists and everything else must be added to `templates/` first. Deployments refuse to
erase such settings unless you add `-e allow_erase=true`. Removing a user also needs it.

This safeguard has gaps, so always read the preview. It misses a setting lost inside an interface that
stays, such as its MTU, and one that starts with the same two words as a line that stays, such as
`aaa authorization commands` next to `aaa authorization exec`.

`.env`, `backups/`, `baselines/` and `rendered/` are ignored by git because they hold secrets.
On Windows, other accounts on the PC may be able to read them. [The lab setup](docs/LAB.md) shows
how to prevent that.
Hiding secrets in drift output is best effort, so check output before sharing it.

## Checks on every push

[The workflow](.github/workflows/checks.yml) is tested locally and has not run on GitHub yet. On every
push and pull request it runs:

- linting, and the tests on Ubuntu and Windows
- playbook syntax, and the security rules against every generated configuration
- a secret scan of the whole git history, with [extra rules](.gitleaks.toml) for switch password
  hashes, which the scanner's built-in rules miss

The scan does not catch SNMP community names. It also runs after the push, so treat any secret it
finds as public: change it, not just the file.

What is left to do is in [the roadmap](docs/ROADMAP.md).

## Layout

```
inventory/hosts.yml   devices, read by both Python and Ansible
devices/              settings per device
templates/            Jinja2 templates, one per device type
policies/             security rules
src/netcfg/           Python package
ansible/              Ansible settings and playbooks
lab/                  four virtual Arista switches
scripts/              Ubuntu setup, the daily check and the demo
samples/              made-up devices and configs for the offline demo and tests
tests/                run with: uv run pytest
.github/              checks that run on every push
docs/                 design, lab setup, demo and roadmap
```
