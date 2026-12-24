# Recording the demo

`scripts/demo.sh` runs the whole demo on the lab switches. You only press Enter, so there is nothing
to type while recording. It runs for under 2 minutes, plus the time you talk, and leaves the switches
as they were.

## Before recording

1. Start the lab and wait until today's daily check has passed, or a real alert may pop up on screen:
   `journalctl --user -u netcfg-check -o cat --since today`
2. Rehearse once without pauses: `bash scripts/demo.sh --auto`
3. Use a clean Ubuntu window, at least 120 columns wide, with a large font. Turn on Do Not Disturb.
4. Run `bash scripts/demo.sh`. When it says "Ready", start recording only that window, for example
   with the Windows Snipping Tool (Win+Shift+R). Each scene starts with a cleared screen.

## What to say

Each row is roughly one press of Enter.

| On screen | Say |
|---|---|
| **1. Someone changes a switch by hand** | "Four virtual Arista switches. Someone logs in to one and adds an SNMP community that can change its settings. Nobody approved it." |
| Drift report | "The tool compares every switch with its approved configuration. It finds exactly that line, and hides the secret." |
| Compliance report | "A second check tests security rules. This line breaks two: it allows writing, and the name is one attackers try first." |
| Change removed | "I undo it, and all four match again." |
| **2. A bad rollout** | "Now the worst case. This rollout would set a wrong password on every switch and lock me out of all of them." |
| Pre-checks scroll by | "It goes to one switch first. It checks the switch, takes a backup and shows the difference." |
| Access denied | "The new password is live, and I am locked out. Ansible cannot fix this, because it cannot log in either." |
| "not yet, checking again" | "But the switch was told to go back by itself unless the change is confirmed within 60 seconds. Nobody is touching it." |
| Rolled back, switches reached: edge1 | "It is back, and the tool verified it. The other three were never touched." |
| Fingerprints | "Every configuration is identical to the one before." |

The wait during the lockout is about a minute. Speed that part up in the edit if you like, but say so
on screen, because the README quotes the real time.

## If something goes wrong

- **You stop it with Ctrl+C:** it removes the hand-made change. A locked-out `edge1` recovers by itself
  within a minute. Run `uv run --env-file .env netcfg drift` before trying again.
- **It refuses to start:** a switch is not running or not in sync. See [the lab setup](LAB.md).

## Check before publishing

Watch the recording once and look for your name, email address, notifications and other windows. The
script prints no real password or hash. The addresses belong to the lab only.
