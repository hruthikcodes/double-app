#!/usr/bin/env bash
# Set up this Ubuntu 24.04 server for Double and deploy it. Safe to re-run: every step checks
# before it changes anything. Steps: packages → PostgreSQL tuning, role and database → the
# `double` service user and directories → production .env (new secrets, only if missing) →
# systemd units, Nginx → first deploy → timers → firewall (80/443) → optional demo accounts.
#
# Usage (as ubuntu, from the repo):
#   deploy/scripts/bootstrap_server.sh [--demo] [--public-host HOST]
#     --demo              also create the demo accounts; their logins are printed once and
#                         saved to ~/double-demo-logins.txt (chmod 600)
#     --public-host HOST  the address people type (default: this server's public IPv4)
set -euo pipefail
# shellcheck source=deploy/scripts/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

demo=0
public_host=${PUBLIC_HOST:-}
while [ $# -gt 0 ]; do
    case $1 in
        --demo) demo=1 ;;
        --public-host)
            public_host=${2:?--public-host needs a value}
            shift
            ;;
        -h | --help)
            sed -n '2,12p' "$0"
            exit 0
            ;;
        *) die "Unknown option: $1" ;;
    esac
    shift
done

require_deploy_user
deploy_user=$(id -un)
deploy_group=$(id -gn)
# shellcheck source=/dev/null
. /etc/os-release
[ "${VERSION_ID:-}" = "24.04" ] || warn "Written for Ubuntu 24.04; this is ${PRETTY_NAME:-unknown}."

# 1. Packages -------------------------------------------------------------------------------
log "Packages"
missing=()
for pkg in postgresql postgresql-contrib nginx python3.12-venv build-essential \
    iptables-persistent rsync curl ca-certificates git; do
    dpkg -s "$pkg" >/dev/null 2>&1 || missing+=("$pkg")
done
if [ ${#missing[@]} -gt 0 ]; then
    echo "iptables-persistent iptables-persistent/autosave_v4 boolean true" | sudo debconf-set-selections
    echo "iptables-persistent iptables-persistent/autosave_v6 boolean true" | sudo debconf-set-selections
    sudo DEBIAN_FRONTEND=noninteractive apt-get update -qq
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "${missing[@]}"
fi
if ! node --version 2>/dev/null | grep -q '^v22\.'; then
    log "Node.js 22 (NodeSource)"
    setup=$(mktemp)
    curl -fsSL https://deb.nodesource.com/setup_22.x -o "$setup"
    sudo -E bash "$setup"
    rm -f "$setup"
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq nodejs
fi
if ! command -v uv >/dev/null; then
    log "uv"
    curl -LsSf https://astral.sh/uv/install.sh | env UV_NO_MODIFY_PATH=1 sh
fi

# 2. PostgreSQL -----------------------------------------------------------------------------
log "PostgreSQL"
if install_file "$REPO_DIR/deploy/postgres/10-double-lowmem.conf" \
    /etc/postgresql/16/main/conf.d/10-double-lowmem.conf; then
    sudo systemctl restart postgresql
    log "Low-memory tuning applied"
fi
psql_admin() { (cd / && sudo -u postgres psql -v ON_ERROR_STOP=1 -qtA -c "$1"); }
if [ "$(psql_admin "select 1 from pg_roles where rolname = 'double'")" != 1 ]; then
    (cd / && sudo -u postgres createuser --no-superuser --no-createdb --no-createrole double)
fi
if [ "$(psql_admin "select 1 from pg_database where datname = 'double'")" != 1 ]; then
    (cd / && sudo -u postgres createdb --owner=double double)
fi

# 3. Service user and directories ----------------------------------------------------------
log "Service user and directories"
if ! id "$SERVICE_USER" >/dev/null 2>&1; then
    sudo useradd --system --user-group --home-dir "$DATA_DIR" --no-create-home \
        --shell /usr/sbin/nologin "$SERVICE_USER"
fi
sudo install -d -m 0755 -o "$deploy_user" -g "$deploy_group" \
    "$APP_ROOT" "$BACKEND_DIR" "$APP_ROOT/scripts" "$WEB_ROOT"
sudo install -d -m 0750 -o "$SERVICE_USER" -g "$SERVICE_USER" "$DATA_DIR" "$UPLOAD_DIR" "$BACKUP_DIR"

# 4. Production settings --------------------------------------------------------------------
if [ -z "$public_host" ]; then
    public_host=$(curl -fsS --max-time 5 https://checkip.amazonaws.com | tr -d '[:space:]') || true
fi
[[ $public_host =~ ^[A-Za-z0-9.-]+$ ]] || die "Could not work out the public address; pass --public-host."
env_file=$BACKEND_DIR/.env
if sudo test -f "$env_file"; then
    log "Keeping the existing $env_file"
else
    log "Writing $env_file with new random secrets"
    secret() { "$PYTHON_BIN" -c 'import secrets; print(secrets.token_urlsafe(48))'; }
    tmp=$(mktemp)
    cat >"$tmp" <<EOF
# Double production settings, written by bootstrap_server.sh on $(date -u +%Y-%m-%d).
# Owned by the double user, mode 600. After editing: sudo systemctl restart double-api
ENVIRONMENT=production
# PostgreSQL over the local socket with peer authentication: no database password needed.
DATABASE_URL=postgresql+psycopg://double@/double?host=/var/run/postgresql
SECRET_KEY=$(secret)
HASH_SECRET=$(secret)
PUBLIC_BASE_URL=http://$public_host
CORS_ORIGINS=http://$public_host
# Phase 8 (HTTPS): set COOKIE_SECURE=true and use https:// above.
COOKIE_SECURE=false
DOCS_MODE=admin
UPLOAD_DIR=$UPLOAD_DIR
EOF
    sudo install -m 0600 -o "$SERVICE_USER" -g "$SERVICE_USER" "$tmp" "$env_file"
    rm -f "$tmp"
fi

# 5. systemd units, Nginx site, double-manage ------------------------------------------------
log "systemd units and Nginx"
sync_config

# 6. First deploy, then the timers ----------------------------------------------------------
sudo systemctl enable double-api.service >/dev/null 2>&1
"$REPO_DIR/deploy/scripts/deploy.sh" --no-pull
sudo systemctl enable --now double-verify.timer double-backup.timer >/dev/null 2>&1

# 7. Firewall: Oracle's Ubuntu image rejects everything except SSH. Open 80 and 443 just
#    before its REJECT rule, and save. (UFW is deliberately not used: it fights these rules.)
log "Firewall: ports 80 and 443"
fw_changed=0
for port in 80 443; do
    rule=(-p tcp -m state --state NEW -m tcp --dport "$port" -j ACCEPT)
    if sudo iptables -C INPUT "${rule[@]}" 2>/dev/null; then
        continue
    fi
    pos=$(sudo iptables -L INPUT --line-numbers -n | awk '$2 == "REJECT" { print $1; exit }')
    if [ -n "$pos" ]; then
        sudo iptables -I INPUT "$pos" "${rule[@]}"
    else
        sudo iptables -A INPUT "${rule[@]}"
    fi
    fw_changed=1
done
if [ "$fw_changed" = 1 ]; then
    sudo netfilter-persistent save >/dev/null 2>&1
    log "iptables rules saved"
fi

# 8. Demo accounts (only with --demo) -------------------------------------------------------
if [ "$demo" = 1 ]; then
    log "Demo accounts"
    staged=$DATA_DIR/demo-logins.txt
    double-manage demo --logins-file "$staged"
    if sudo test -f "$staged"; then
        sudo install -m 0600 -o "$deploy_user" -g "$deploy_group" "$staged" "$HOME/double-demo-logins.txt"
        sudo rm -f "$staged"
        log "Demo logins saved to $HOME/double-demo-logins.txt (chmod 600)"
    fi
fi

# 9. Check ----------------------------------------------------------------------------------
wait_for_health http://127.0.0.1/api/health 10 >/dev/null || die "Health check through Nginx failed."
if body=$(curl -fsS --max-time 5 "http://$public_host/api/health" 2>/dev/null); then
    log "http://$public_host/api/health → $body"
else
    warn "http://$public_host/api/health did not answer from the server itself; try it from your computer."
fi
log "Double is live at http://$public_host"
