#!/bin/sh
# Dry-run by default. Usage: deploy.sh [--apply]
# Run ON THE SERVER, from the repository checkout. Never run without approval.
set -eu
APPLY=0; [ "${1:-}" = "--apply" ] && APPLY=1
run() { echo "+ $*"; [ "$APPLY" -eq 1 ] && "$@" || true; }

run sudo useradd --system --home /opt/galaxy-core --shell /usr/sbin/nologin galaxy-core
run sudo mkdir -p /opt/galaxy-core/app /opt/galaxy-core/sites /etc/galaxy-core
run sudo rsync -a --delete --exclude .git --exclude tests core/ /opt/galaxy-core/app/
run sudo python3 -m venv /opt/galaxy-core/venv
run sudo /opt/galaxy-core/venv/bin/pip install /opt/galaxy-core/app
run sudo chown -R galaxy-core:galaxy-core /opt/galaxy-core
run sudo cp deploy/galaxy-core/galaxy-core-web.service /etc/systemd/system/
run sudo systemctl daemon-reload
echo "Next: create /etc/galaxy-core/galaxy-core.env, then: systemctl enable --now galaxy-core-web"
