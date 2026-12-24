# Design

Lab platform chosen 2026-12-24: Arista cEOS.

## Purpose

Automate the network change cycle on a lab anyone can rebuild:
back up configurations, find drift and policy violations, and deploy changes that undo
themselves when validation fails.

It is not a replacement for a production tool, has no web interface, and supports one
vendor well before adding a second.

## Two tools, two jobs

| | Netmiko and Python | Ansible |
|---|---|---|
| Job | Read: backup, drift, compliance | Change: pre-check, deploy, validate, roll back |
| Why | Comparison logic is easy to test in Python | Batches and stop-on-failure are built in |

Both read `inventory/hosts.yml`, so they cannot disagree about which devices exist.

## Drift and compliance are different questions

- **Drift:** does the device differ from its approved baseline?
- **Compliance:** does the configuration break a security rule?

A device can match its baseline and still be non-compliant, so each gets its own check.

## Rollback must replace, not merge

Sending an old configuration normally merges it. Lines added by the bad change stay behind.
Rollback therefore needs a full replace. On Arista EOS, Ansible's `eos_config` offers
`replace: config`, which uses a configuration session and `rollback clean-config`.

## Security choices

- Credentials come from environment variables, never from the inventory.
- SSH host keys are verified. Netmiko's default accepts any key.
- Real configurations never enter git. Only made-up samples do.
- Drift compares real text, then hides secrets, so a changed password is still reported.
- A cut-off read is an error and is never saved as a backup.
- A device that could not be checked makes the run fail. It never counts as clean.

## Lab platform

| | Arista cEOS (chosen) | Cisco IOS |
|---|---|---|
| Access | Free image, needs an arista.com account | Needs licensed images or a hosted Cisco sandbox |
| Runs as | Container, under containerlab | Usually a virtual machine |
| CLI | Close to Cisco IOS | The one most employers name |
| Rollback | Configuration sessions | `configure replace` |

Changing platform later would affect the inventory, templates, compliance rules and playbooks. Backup and
drift code stays the same, because Netmiko handles the vendor difference.
