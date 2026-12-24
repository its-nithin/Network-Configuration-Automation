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
| Why | Comparison logic is easy to test in Python | Batches and switch modules are built in |

Both read `inventory/hosts.yml`, so they cannot disagree about which devices exist.

## Drift and compliance are different questions

- **Drift:** does the device differ from its approved baseline?
- **Compliance:** does the configuration break a security rule?

A device can match its baseline and still be non-compliant, so each gets its own check.

## Rollback must replace, not merge

Sending an old configuration normally merges it. Lines added by the bad change stay behind.
Every deployment therefore replaces the full configuration: an EOS configuration session starts
with `rollback clean-config`, then loads the generated file.

The price is that everything the template does not cover is erased. The playbook therefore stops
when a kind of setting would disappear completely, such as the only VLAN or the routing section.

## The switch undoes a bad change, not Ansible

A change can cut off the access that Ansible would need to undo it. So the session is committed
with `commit timer`, and the switch reverts by itself unless the change is confirmed in time.

1. Commit with the timer.
2. Drop the SSH connection and log in again. An open connection survives a broken password.
3. Compare interfaces, ports, neighbors and a ping to every peer with the values from before.
   Interfaces with an IP address and physical ports are separate lists: a port that loses its
   address can still be connected.
4. Confirm if all is well. Otherwise cancel the session, or let the timer run out.
5. After a rollback, compare the running configuration with the baseline. The playbook reports a
   verified rollback only when they match, and always ends with an error.

## A rollout stops at the first failed batch

Devices are deployed in inventory order: one, then two, then the rest.

- **Every batch first checks that all earlier devices succeeded.** Ansible alone goes on after a
  partly failed batch.
- **Devices in a batch run independently** (`strategy: free`). In step, a failure on one could end
  the run after its neighbor's change is live but before it is saved.
- **Linked devices never share a batch,** or a failure on one would fail the other's validation.
  The inventory order ensures this. Nothing checks it automatically.
- **A stopped rollout is finished by running it again.** Completed devices need no change.

There is no automatic rollback of devices that already succeeded: they passed validation.

## Why plain commands

The playbook drives the session with plain commands, because `eos_config` has no commit timer.

## Security choices

- Credentials come from environment variables, never from the inventory.
- SSH host keys are verified. Netmiko's default accepts any key.
- File permissions protect secrets only on a Linux drive. On a Windows drive the project folder itself
  has to be restricted, as [the lab setup](LAB.md) describes.
- Real configurations never enter git. Only made-up samples do.
- Drift compares real text, then hides secrets, so a changed password is still reported.
- When a switch rejects a line during a deployment, Ansible prints that line, even if it holds a
  secret. Check the output of a failed deployment before sharing it.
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
