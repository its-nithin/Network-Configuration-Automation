# Lab setup

Builds four Arista cEOS switches inside Ubuntu (WSL): `edge1`, `edge2` and `edge3`, each linked to
`core1`. Together they use about 5 GB of memory. Do the steps in order. Unless a step says otherwise, run commands in an Ubuntu terminal.

## 1. Get the switch image

1. Create a free account at <https://www.arista.com>.
2. Under Support, then Software Download, get **cEOS64-lab**, version 4.32.0F or newer.
   The file is named like `cEOS64-lab-4.32.0F.tar.xz`.

The license does not let you share this image. Never commit it (`.gitignore` already blocks it).

## 2. Disconnect Docker Desktop from Ubuntu

containerlab needs Docker running inside Ubuntu, and Docker Desktop's version gets in the way.
Docker Desktop keeps working on Windows.

1. In Docker Desktop, open Settings, Resources, WSL integration.
2. Turn off "Enable integration with my default WSL distro" and the switch for Ubuntu. Apply.
3. In PowerShell, restart Ubuntu: `wsl --terminate Ubuntu`
4. In Ubuntu, `ls -l /usr/bin/docker` should say "No such file". If it still shows a link to
   `docker-desktop`, remove the link with `sudo rm /usr/bin/docker`.

## 3. Install Docker and containerlab

In PowerShell, from the project folder:

```powershell
wsl -d Ubuntu -- bash scripts/install-lab-tools.sh
```

Type your Ubuntu password when asked. The prompt gives up after a few minutes. Wait for
`INSTALL FINISHED`.

[The script](../scripts/install-lab-tools.sh) removes a dead Docker Desktop link if there is one,
installs Docker and containerlab, and gives your user access to both. All WSL distributions share
one network, so it also stops Docker from changing the forwarding policy that another
distribution, such as an OpenStack lab, may rely on.

Members of these two groups effectively have root access inside Ubuntu.

Run `wsl --terminate Ubuntu` in PowerShell again, reopen Ubuntu, and check:

```bash
docker version
containerlab version
```

## 4. Prepare the project

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Reopen Ubuntu, then:

```bash
cd "/mnt/c/College/Network Configuration Automation"
source scripts/wsl-env.sh
uv sync --group ansible
uv run ansible-galaxy collection install -r ansible/requirements.yml
cp .env.example .env
```

Open `.env` and set both `NETCFG_USERNAME` and `NETCFG_PASSWORD` to `admin`, the default login
of these lab switches.

The project folder will hold passwords and real configurations. A folder created directly on `C:` is
usually open to every account on the PC. Limit it to yourself, Windows and administrators. In
PowerShell, from the project folder:

```powershell
icacls . /inheritance:r /grant:r "${env:USERNAME}:(OI)(CI)F" "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F"
```

To undo it, run `icacls . /reset`.

Run the `cd` and `source` lines in every new terminal.

## 5. Start the lab

Change the path to match your download:

```bash
docker import /mnt/c/Users/YOUR_NAME/Downloads/cEOS64-lab-4.32.0F.tar.xz ceos:lab
containerlab deploy -t lab/topology.clab.yml
```

Keep an Ubuntu terminal open while you use the lab. WSL shuts Ubuntu down soon after the last
one closes, and the switches stop with it.

After every deploy, record the switches' SSH keys. The first command removes old ones, because a
new deploy can create new keys. Accepting keys without checking them is fine here only
because the switches run on your own computer.

```bash
mkdir -p -m 700 ~/.ssh
for ip in 172.20.20.1{1..4}; do ssh-keygen -R $ip 2>/dev/null; done
ssh-keyscan 172.20.20.1{1..4} >> ~/.ssh/known_hosts
```

If `ssh-keyscan` prints nothing, the switches are still starting. Wait a minute and repeat it.

## 6. Prove it works

```bash
uv run --env-file .env ansible-playbook ansible/playbooks/precheck.yml
uv run --env-file .env netcfg backup
```

Approve those first backups as the baselines, then check for drift:

```bash
mkdir -p baselines
for d in edge1 edge2 edge3 core1; do cp "$(ls backups/$d/*.cfg | tail -1)" "baselines/$d.cfg"; done
uv run --env-file .env netcfg drift
```

All four should be "in sync". Now make an unapproved change on `edge1`. The password is
`admin`:

```bash
ssh admin@172.20.20.12
```

```
enable
configure
ntp server 203.0.113.99
end
exit
```

```bash
uv run --env-file .env netcfg drift
```

Phase 1 is done when this reports `edge1: DRIFT` with only that NTP line.

Finally, check every switch against the security rules. All should be compliant, even with the
extra time server. The rule only asks whether the approved server is configured. Finding lines
that should not be there is the job of drift detection.

```bash
uv run --env-file .env netcfg compliance
```

## 7. Deploy a change, then break one

If you made the unapproved change in step 6, undo it first with `no ntp server 203.0.113.99`.
Devices with unapproved changes are refused.

Then set `NETCFG_ADMIN_SECRET_HASH` in `.env`, as `.env.example` describes, and preview what a
deployment would change. Nothing is applied:

```bash
uv run --env-file .env ansible-playbook ansible/playbooks/deploy.yml -e target=edge1
```

Add `-e apply=true` to deploy it. Run it a second time, and it should report "No change needed".

Now deploy a wrong address, which breaks the link to `core1`:

```bash
mkdir -p rendered/broken
sed 's#198.51.100.1/31#198.51.100.7/31#' rendered/edge1.cfg > rendered/broken/edge1.cfg
uv run --env-file .env ansible-playbook ansible/playbooks/deploy.yml \
  -e target=edge1 -e apply=true -e commit_seconds=60 -e candidate_dir=rendered/broken
```

It should end with "Deployment failed and was rolled back. The old configuration is verified."

## 8. Roll a change out in stages

Add a second log server for every switch in `devices/common.yml`:

```yaml
logging_hosts: [192.0.2.20, 192.0.2.21]
```

Preview all four switches, then deploy:

```bash
uv run --env-file .env ansible-playbook ansible/playbooks/deploy.yml -e target=eos
uv run --env-file .env ansible-playbook ansible/playbooks/deploy.yml -e target=eos -e apply=true
```

`edge1` goes first, then `edge2` and `edge3` together, then `core1`. It takes about a minute.

For the best demo, roll out a password that would lock you out of every switch:

```bash
NETCFG_ADMIN_SECRET_HASH="$(openssl passwd -6 not-the-password)" \
  uv run --env-file .env ansible-playbook ansible/playbooks/deploy.yml \
  -e target=eos -e apply=true -e commit_seconds=60
```

`edge1` gets locked out, reverts by itself, and the other three are never touched.

## 9. Check the network every day

```bash
bash scripts/install-schedule.sh lab
```

`lab` skips the check while the lab is off. For real devices leave it out. Then a device that cannot
be reached always raises an alert.

Once a day this backs up every switch, then looks for unapproved changes and broken security
rules. If something is wrong, it checks again after a minute and then shows a Windows
notification. No notification means that all is well, or that nothing ran: it cannot run while the
PC, Ubuntu or the lab is off. It looks every 15 minutes whether today's check is still due.

| Goal | Command |
|---|---|
| See the results | `journalctl --user -u netcfg-check -o cat --since today` |
| Check again today | `rm ~/.local/state/netcfg/last-check; systemctl --user start netcfg-check` |
| Remove the schedule | `bash scripts/install-schedule.sh remove` |

Approved deployments update the baseline, so they do not raise an alert. A deployment that is being
rolled back at that moment can. Old backups are never deleted.

If you move or rename the project folder, run `install-schedule.sh lab` again. Until then the check
fails without a notification, because the schedule still points to the old folder.

## Stop or reset

| Goal | Command |
|---|---|
| Stop, keep device state | `containerlab destroy -t lab/topology.clab.yml` |
| Stop and wipe device state | `containerlab destroy -t lab/topology.clab.yml --cleanup` |

Only changes saved on the switch with `write` survive a stop. Edited files in `lab/configs/` are
only loaded after a wipe.

## If something goes wrong

| Symptom | Try |
|---|---|
| `permission denied` from Docker or containerlab | Restart Ubuntu so the new groups apply |
| "running configuration is empty or cut off" | The switch is still starting. Wait and retry |
| "not found in known_hosts", or a changed host key | Repeat the SSH key commands from step 5 |
| Lab broken after closing Ubuntu or restarting Windows | Destroy, deploy, then repeat the SSH key commands |
| `uv run` stops working in PowerShell | `uv` was run in Ubuntu without `source scripts/wsl-env.sh`, which replaced the Windows environment. Run `uv sync` in PowerShell |
| `core1` cannot ping 198.51.100.1 | A known WSL issue. In Ubuntu: `docker exec clab-netcfg-core1 iptables -P INPUT ACCEPT`, and the same for the other switches |
| No pop-up from the daily check | Do Not Disturb sends notifications straight to the notification center (Win+N). Turn it off, or look there |
| A switch keeps restarting | `docker logs clab-netcfg-core1` |

Sources: [containerlab on Windows](https://containerlab.dev/windows/),
[containerlab cEOS](https://containerlab.dev/manual/kinds/ceos/)
