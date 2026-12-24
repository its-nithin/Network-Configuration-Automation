# Roadmap

Each phase ends with something you can demonstrate. Finish its "done when" check before
starting the next one.

| Phase | Capability | Status |
|---|---|---|
| 0. Starter | Offline backup and drift | Done |
| 1. Lab | "Automated configuration backups using Netmiko" | Files ready, not yet run |
| 2. Compliance | "Compliance checks", "policy violations" | |
| 3. Templates | "Jinja2 configuration templates" | |
| 4. Safe deployment | "Pre-change checks, post-deployment validation, rollback" | |
| 5. Staged rollout | "Staged deployment workflows" | |
| 6. Automation and write-up | "Automated" | |

## Phase 1: Lab

The lab files are in `lab/`. Follow [the lab setup](LAB.md) to install the tools, start both
switches, and run backup, drift and the Ansible pre-check against them.

**Done when:** you change a line by hand on `edge1`, and `netcfg drift` reports exactly that line.

## Phase 2: Compliance

Add `policies/baseline.yml` and a `netcfg compliance` command. A rule could look like this:

```yaml
- id: SSH-01
  title: Idle SSH sessions are closed
  severity: medium
  section: management ssh
  require: '^idle-timeout ([1-9]|10)$'
- id: SNMP-01
  title: No writable SNMP communities
  severity: high
  forbid: '^snmp-server community \S+ rw'
```

Start with 8 to 10 rules covering SSH, Telnet, SNMP, NTP, logging, AAA and password storage.
Write a passing and a failing test for every rule.

**Done when:** `edge1` in the samples fails SSH-01 and SNMP-01, `core1` passes both, and the
report exists as text and JSON.

## Phase 3: Templates

Move device values into YAML files and generate full configurations with Jinja2. Use
`StrictUndefined`, so a missing value is an error and not a blank line.

Git holds the templates and values, never the secrets, which are filled in at deploy time.
After a validated deployment, save the running configuration as the local baseline. Devices add
their own defaults and ordering, so the generated file itself would always look like drift.

**Done when:** you deploy a generated configuration and save the baseline, drift then reports
"in sync", and deploying the same configuration again changes nothing.

## Phase 4: Safe deployment (one device)

Build one playbook with these steps:

1. **Pre-check:** right device, reachable, neighbors up, no unexpected drift, compliant candidate.
2. **Backup:** stop if it fails.
3. **Dry run:** show the difference and wait for approval.
4. **Deploy:** use a full replace.
5. **Validate:** compare interfaces, routes and reachability with the values from step 1.
6. **Roll back:** on failure, replace with the backup, validate again, and exit with an error.

A change can also cut off management access, and then Ansible cannot reach the device to undo it.
Look at EOS `commit timer`, which reverts by itself unless confirmed.

**Done when:** you deploy a change that breaks a link, and the device returns to its exact
previous configuration with nobody touching it. Record this. It is your best demo.

## Phase 5: Staged rollout

Add more devices and deploy to one test device, then small batches, then the rest. Use Ansible's
`serial` and `max_fail_percentage: 0`.

**Done when:** a failure on the first device leaves every other device untouched.

## Phase 6: Automation and write-up

- GitHub Actions: lint, tests, Ansible syntax check and secret scanning on every push.
- Scheduled backup and drift checks from Ubuntu, with an alert when the exit code is not 0.
- README: architecture diagram, demo recording and measured results.

**Done when:** a stranger can clone the repository and run the offline demo from the README.

## Working habits

- One branch and pull request per phase, with tests written before the code.
- Run `uv run pytest` and `uv run ruff check .` before each commit.
- Call a feature finished only once its "done when" check passes.
