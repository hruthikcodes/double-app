# Shared settings and helpers for Double's server scripts. Source it; don't run it.
# shellcheck shell=bash
# shellcheck disable=SC2034  # the settings below are used by the scripts that source this file

DOMAIN=nextbanyan.in                 # also in deploy/nginx/double.conf
APP_ROOT=/opt/double                 # code the services run (owned by the deploy user)
BACKEND_DIR=$APP_ROOT/backend        # synced from the repo; holds the production .env
WEB_ROOT=/var/www/double             # built React app served by Nginx
DATA_DIR=/var/lib/double             # home of the `double` service user
UPLOAD_DIR=$DATA_DIR/uploads         # insights screenshots (never under the web root)
BACKUP_DIR=/var/backups/double       # nightly dumps, kept 7 days
SERVICE_USER=double
PYTHON_BIN=/usr/bin/python3.12

REPO_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
export PATH="$HOME/.local/bin:$PATH"

log() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!! \033[0m %s\n' "$*" >&2; }
die() {
    printf '\033[1;31mxx \033[0m %s\n' "$*" >&2
    exit 1
}

require_deploy_user() {
    [ "$(id -u)" -ne 0 ] || die "Run this as the deploy user (ubuntu), not root; it uses sudo where needed."
    sudo -n true 2>/dev/null || die "This script needs passwordless sudo."
}

# install_file SRC DEST [MODE]: copy SRC to DEST (owned by root) when the content differs.
# Returns 0 when DEST changed, 1 when it was already up to date.
install_file() {
    local src=$1 dest=$2 mode=${3:-0644}
    if sudo test -f "$dest" && sudo cmp -s "$src" "$dest"; then
        return 1
    fi
    sudo install -D -m "$mode" -o root -g root "$src" "$dest"
    return 0
}

# Install the systemd units, the Nginx site and the double-manage helper from the repo,
# reloading systemd / Nginx only when something changed.
sync_config() {
    local units_changed=0 nginx_changed=0 f
    for f in "$REPO_DIR"/deploy/systemd/*.service "$REPO_DIR"/deploy/systemd/*.timer; do
        if install_file "$f" "/etc/systemd/system/$(basename "$f")"; then
            units_changed=1
        fi
    done
    if [ "$units_changed" = 1 ]; then
        sudo systemctl daemon-reload
        log "systemd units updated"
    fi

    install_file "$REPO_DIR/deploy/scripts/double-manage" /usr/local/bin/double-manage 0755 || true

    if install_file "$REPO_DIR/deploy/nginx/double.conf" /etc/nginx/sites-available/double; then
        nginx_changed=1
    fi
    if [ "$(readlink /etc/nginx/sites-enabled/double 2>/dev/null)" != /etc/nginx/sites-available/double ]; then
        sudo ln -sfn /etc/nginx/sites-available/double /etc/nginx/sites-enabled/double
        nginx_changed=1
    fi
    if [ -e /etc/nginx/sites-enabled/default ]; then
        sudo rm -f /etc/nginx/sites-enabled/default
        nginx_changed=1
    fi
    if [ "$nginx_changed" = 1 ]; then
        sudo nginx -t -q || die "Nginx rejected the new config (see above); the old one is still live."
        sudo systemctl reload nginx
        log "Nginx config updated"
    fi
}

# wait_for_health URL SECONDS [CURL_ARGS...]: poll until the health endpoint reports ok; prints the body.
wait_for_health() {
    local url=$1 tries=$2 body i
    shift 2
    for ((i = 0; i < tries; i++)); do
        if body=$(curl -fsS --max-time 3 "$@" "$url" 2>/dev/null) && [[ $body == *'"status":"ok"'* ]]; then
            printf '%s\n' "$body"
            return 0
        fi
        sleep 1
    done
    return 1
}

# wait_for_site SECONDS: the same check through Nginx over HTTPS, certificate included. The VM
# cannot reach its own public IP, so the domain is resolved to this machine.
wait_for_site() {
    wait_for_health "https://$DOMAIN/api/health" "$1" --resolve "$DOMAIN:443:127.0.0.1"
}
