#!/usr/bin/env bash
# Deploy the current code on this server: git pull → backend + dependencies → config →
# migrations → restart the API → frontend build → publish → health check. Safe to re-run.
# The API restarts right after the migrations (not after the ~45 s frontend build), so old API
# code never runs against a new schema for long; the previous frontend keeps working meanwhile.
# Usage (as ubuntu): deploy/scripts/deploy.sh [--no-pull]
# The server must have been set up once with deploy/scripts/bootstrap_server.sh.
set -euo pipefail
# shellcheck source=deploy/scripts/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

pull=1
for arg in "$@"; do
    case $arg in
        --no-pull) pull=0 ;;
        -h | --help)
            sed -n '2,5p' "$0"
            exit 0
            ;;
        *) die "Unknown option: $arg" ;;
    esac
done

require_deploy_user
[ -d "$APP_ROOT" ] || die "$APP_ROOT is missing: run deploy/scripts/bootstrap_server.sh first."
command -v uv >/dev/null || die "uv is not installed (bootstrap_server.sh installs it)."
cd "$REPO_DIR"

# 1. Code ---------------------------------------------------------------------------------
if [ "$pull" = 1 ]; then
    if git rev-parse --abbrev-ref --symbolic-full-name '@{u}' >/dev/null 2>&1; then
        log "Pulling $(git rev-parse --abbrev-ref HEAD)"
        git pull --ff-only
    else
        warn "No upstream branch is set; deploying the local checkout as it is."
    fi
fi
commit=$(git rev-parse --short HEAD)
if [ -n "$(git status --porcelain)" ]; then
    warn "The checkout has uncommitted changes; they are deployed too."
fi

# 2. Backend ------------------------------------------------------------------------------
log "Backend → $BACKEND_DIR"
# The production .env and the virtualenv live only on the server, so they are excluded (which
# also protects them from --delete).
rsync -a --delete \
    --exclude='/.env' --exclude='/.venv/' --exclude='/tests/' --exclude='/uploads/' \
    --exclude='__pycache__/' --exclude='.pytest_cache/' --exclude='.ruff_cache/' \
    backend/ "$BACKEND_DIR/"
install -m 0755 deploy/scripts/backup.sh "$APP_ROOT/scripts/backup.sh"
(
    cd "$BACKEND_DIR"
    # A self-contained venv on the system Python (the service user cannot read ~/.cache).
    UV_LINK_MODE=copy UV_PYTHON="$PYTHON_BIN" UV_PYTHON_DOWNLOADS=never \
        uv sync --frozen --no-dev --compile-bytecode --quiet
    .venv/bin/python -m compileall -q app alembic
)
# uv copies packages with its cache's owner-only modes; the service user must be able to read
# them. Everything except the production .env (mode 600, owned by double) is readable code.
find "$BACKEND_DIR" -mindepth 1 -maxdepth 1 ! -name .env -exec chmod -R go+rX,go-w {} +

# 3. systemd units, Nginx site, double-manage ----------------------------------------------
sync_config

# 4. Database, then the API on the new code ---------------------------------------------------
log "Migrations"
double-manage alembic upgrade head
double-manage seed

log "Restarting double-api"
sudo systemctl restart double-api
if ! wait_for_health http://127.0.0.1:8000/api/health 45 >/dev/null; then
    sudo journalctl -u double-api -n 40 --no-pager >&2 || true
    die "double-api did not become healthy after the restart (log above)."
fi

# 5. Frontend -------------------------------------------------------------------------------
log "Frontend build"
(
    cd frontend
    lock=$(sha256sum package-lock.json | cut -d' ' -f1)
    if [ ! -d node_modules ] || [ "$(cat node_modules/.deploy-lock 2>/dev/null)" != "$lock" ]; then
        npm ci --no-audit --no-fund --maxsockets=4
        echo "$lock" >node_modules/.deploy-lock
    fi
    NODE_OPTIONS=--max-old-space-size=1024 npm run build --silent
)
# New assets first, then index.html, so no visitor gets a page whose files are missing. Old
# assets stay for a week for tabs that are still open (they then offer "Double has been updated").
rsync -a frontend/dist/assets/ "$WEB_ROOT/assets/"
rsync -a --exclude='/assets/' frontend/dist/ "$WEB_ROOT/"
find "$WEB_ROOT/assets" -type f -mtime +7 -delete

# 6. Check the whole path (Nginx → API → PostgreSQL) -----------------------------------------
body=$(wait_for_health http://127.0.0.1/api/health 15) || die "The health check through Nginx failed."
log "Healthy through Nginx: $body"
printf '%s %s\n' "$commit" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" >"$APP_ROOT/DEPLOYED"
log "Deployed $commit"
