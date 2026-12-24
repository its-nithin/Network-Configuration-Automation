# Lab setup

Builds two Arista cEOS switches, `core1` and `edge1`, inside Ubuntu (WSL). Do the steps in
order. Unless a step says otherwise, run commands in an Ubuntu terminal.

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
for ip in 172.20.20.11 172.20.20.12; do ssh-keygen -R $ip 2>/dev/null; done
ssh-keyscan 172.20.20.11 172.20.20.12 >> ~/.ssh/known_hosts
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
for d in core1 edge1; do cp "$(ls backups/$d/*.cfg | tail -1)" "baselines/$d.cfg"; done
uv run --env-file .env netcfg drift
```

Both should be "in sync". Now make an unapproved change on `edge1`. The password is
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
| `core1` cannot ping 198.51.100.1 | A known WSL issue. In Ubuntu: `docker exec clab-netcfg-core1 iptables -P INPUT ACCEPT`, and the same for `edge1` |
| A switch keeps restarting | `docker logs clab-netcfg-core1` |

Sources: [containerlab on Windows](https://containerlab.dev/windows/),
[containerlab cEOS](https://containerlab.dev/manual/kinds/ceos/)
