# Load inside Ubuntu, from any folder, with:  source scripts/wsl-env.sh
# Keeps the Linux virtual environment out of the project folder, because Windows
# already has its own .venv there and the two cannot be shared.
_netcfg_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export UV_PROJECT_ENVIRONMENT="$HOME/.venvs/netcfg"
export ANSIBLE_CONFIG="$_netcfg_root/ansible/ansible.cfg"
unset _netcfg_root
# containerlab keeps device disks here, because they need Linux file permissions.
export CLAB_LABDIR_BASE="$HOME/clab"
mkdir -p "$CLAB_LABDIR_BASE"
