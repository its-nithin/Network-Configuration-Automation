#!/usr/bin/env bash
# Step 3 of docs/LAB.md: install Docker and containerlab inside Ubuntu (WSL).
# Run from PowerShell in the project folder:
#   wsl -d Ubuntu -- bash scripts/install-lab-tools.sh
# Asks for your Ubuntu password. Safe to run again.
set -euo pipefail

# Remove only a dead link left behind by Docker Desktop, never a real program.
if [ -L /usr/bin/docker ]; then
    target="$(readlink /usr/bin/docker)"
    if [[ "$target" != /mnt/wsl/docker-desktop/* ]]; then
        echo "Stopped: /usr/bin/docker points to $target, which is not Docker Desktop."
        exit 1
    elif [ -e /usr/bin/docker ]; then
        echo "Stopped: Docker Desktop is still connected. See step 2 of docs/LAB.md."
        exit 1
    fi
    echo "== Removing the dead Docker Desktop link"
    sudo rm /usr/bin/docker
fi

# WSL distributions share one network, so leave the forwarding policy alone.
if [ ! -e /etc/docker/daemon.json ]; then
    echo "== Writing /etc/docker/daemon.json"
    sudo mkdir -p /etc/docker
    echo '{"ip-forward-no-drop": true}' | sudo tee /etc/docker/daemon.json
fi

echo "== Installing Docker"
sudo apt-get update
sudo apt-get install -y --no-install-recommends docker.io xz-utils openssl

echo "== Installing containerlab"
installer="$(mktemp)"
curl -fsSL https://get.containerlab.dev -o "$installer"
bash "$installer" --verify-checksum
rm "$installer"

echo "== Giving $USER access"
sudo usermod -aG docker,clab_admins "$USER"

echo "INSTALL FINISHED"
