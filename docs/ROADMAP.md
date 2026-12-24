# Roadmap

Each phase ends with something you can demonstrate. Finish its "done when" check before
starting the next one.

| Phase | Capability | Status |
|---|---|---|
| 0. Starter | Offline backup and drift | Done |
| 1. Lab | "Automated configuration backups using Netmiko" | Done |
| 2. Compliance | "Compliance checks", "policy violations" | Done |
| 3. Templates | "Jinja2 configuration templates" | Done |
| 4. Safe deployment | "Pre-change checks, post-deployment validation, rollback" | Done |
| 5. Staged rollout | "Staged deployment workflows" | Done |
| 6. Automation and write-up | "Automated" | |

## Phase 1: Lab

The lab files are in `lab/`. Follow [the lab setup](LAB.md) to install the tools, start the
switches, and run backup, drift and the Ansible pre-check against them.

**Done when:** you change a line by hand on `edge1`, and `netcfg drift` reports exactly that line.
Verified on 2026-12-24 with cEOS 4.36.4M.

## Phase 2: Compliance

`netcfg compliance` checks each device against the rules in
[policies/baseline.yml](../policies/baseline.yml): SSH, Telnet, the management API, SNMP, time,
logging, login permissions and password storage. Every rule has a passing and a failing test.

**Done when:** `edge1` in the samples fails SSH-01 and SNMP-01, `core1` passes both, and the
report exists as text and JSON.

All lab switches pass all ten rules. The violations themselves have only been tested with sample
files. EOS hides settings that are at their default, so check a new rule against real output.

## Phase 3: Templates

`netcfg render` builds each full configuration from `devices/`, `templates/` and the inventory.
Git holds the templates and values, never the secrets, which come from the environment.

**Done when, in the lab:** you deploy a generated configuration, drift then reports "in sync", and
deploying the same configuration again changes nothing. Verified on `edge1` on 2026-12-24.

The baseline is read back from the device, never copied from the generated file. Devices add
defaults and reorder lines, so the generated file itself would always look like drift.

## Phase 4: Safe deployment (one device)

`ansible/playbooks/deploy.yml` checks, backs up, previews, deploys, validates and confirms. See
[the design](DESIGN.md) for how the rollback works, and [the lab setup](LAB.md) to try it.

**Done when:** you deploy a change that breaks a link, and the device returns to its exact
previous configuration with nobody touching it. Record this. It is your best demo.

Verified on `edge1` on 2026-12-24, comparing the full configuration before and after:

| Change | What happened |
|---|---|
| Good change | Deployed, saved and approved as the baseline |
| Same change again | No change |
| Invalid command | Rejected while loading, never applied |
| Wrong link address | Ping failed, cancelled, old configuration back |
| Wrong admin password | New login failed, the switch reverted by itself |
| Wrong management address | Contact lost, the switch reverted by itself |
| Unapproved change already on the switch | Stopped before loading anything |

Added after a code review, verified on `core1` and `edge2` on the same day:

| Change | What happened |
|---|---|
| Port without an IP address shut down | Noticed and rolled back. The earlier version accepted it |
| Link removed without saying so | Rolled back |
| Link removed with `expect_down` | Deployed. A misspelled name is refused |
| VLAN and access list that the template does not cover | Refused, or erased with `allow_erase` |

Validation compares interfaces, ports, neighbors and a ping to every peer. It does not compare routes
or VLAN membership: the lab has neither yet.

## Phase 5: Staged rollout

`deploy.yml -e target=eos` deploys to one switch, then two, then the rest. [The
design](DESIGN.md) explains the choices, and [the lab setup](LAB.md) shows how to try it.

**Done when:** a failure on the first device leaves every other device untouched.

Verified on four switches on 2026-12-24. In the first three tests, every switch had a change waiting:

| Situation | What happened |
|---|---|
| Wrong link address on the first switch | Rolled back, the other three never attempted |
| Wrong password hash for every switch | First switch locked out and reverted by itself, the other three never attempted |
| Wrong link address on one of the pair | Rolled back, its partner finished and was saved, `core1` never attempted |
| One of the pair unreachable | Rollout stopped before `core1` |
| Same rollout after fixing the cause | Finished switches unchanged, the rest completed |
| Change live, but approving it failed | Rollout stopped, and the error says how to recover |
| Good change on all four | All deployed, saved and in sync |

## Phase 6: Automation and write-up

- GitHub Actions: lint, tests, Ansible syntax check and secret scanning on every push. Written and
  tested locally on 2026-12-24, not yet run on GitHub.
- Scheduled backup, drift and compliance checks from Ubuntu, with a Windows notification when
  something is wrong. Done, verified on 2026-12-24.
- README: architecture diagram and measured results are done.
- Demo: the script and [what to say](DEMO.md) are ready. The recording is not made yet.

**Done when:** a stranger can clone the repository and run the offline demo from the README.

## Working habits

- One branch and pull request per phase, with tests written before the code.
- Run `uv run pytest` and `uv run ruff check .` before each commit.
- Call a feature finished only once its "done when" check passes.
