# Deploying and running NextBanyan

NextBanyan runs on one small Oracle Cloud VM: `VM.Standard.E2.1.Micro` (x86_64, 1 GB RAM + 4 GB swap,
Ubuntu 24.04). Everything runs natively under systemd, with no Docker: PostgreSQL 16, Nginx and
the API (FastAPI on Uvicorn).

**Live at:** <https://nextbanyan.in> (server IP 140.245.203.219). HTTP, `www` and the bare IP redirect there.

```
 browser ──► Nginx :443 ┬─ /        → /var/www/double (built React app; unknown paths → index.html)
                        └─ /api/*   → 127.0.0.1:8000 double-api (Uvicorn, 1 worker, user `double`)
                                          └─► PostgreSQL 16 `double` (local socket, peer auth)
 timers: double-verify (hourly) · double-backup (nightly 02:30 IST → /var/backups/double, 7 days)
```

## Where things live

| Path | What | Owner / mode |
|---|---|---|
| `~/projects/double-app` | Git checkout. Deploys run from here. | ubuntu |
| `/opt/double/backend` | The backend the services run (synced from the checkout) + its `.venv` | ubuntu |
| `/opt/double/backend/.env` | **Production settings and secrets** | `double:double` 600 |
| `/opt/double/scripts/backup.sh` | Backup script used by the timer | ubuntu |
| `/opt/double/DEPLOYED` | Commit and time of the last deploy | ubuntu |
| `/var/www/double` | Built frontend served by Nginx | ubuntu |
| `/var/lib/double/uploads` | Insights screenshots, drafts, portfolios (never served by Nginx; the API checks access) | `double` 750 |
| `/var/backups/double` | Nightly database dumps and uploads archives, 7 days | `double` 750 |
| `/etc/nginx/sites-available/double` | Nginx site (from `deploy/nginx/double.conf`) | root |
| `/etc/systemd/system/double-*` | Units and timers (from `deploy/systemd/`) | root |
| `/usr/local/bin/double-manage` | Admin CLI wrapper (from `deploy/scripts/double-manage`) | root |
| `/etc/postgresql/16/main/conf.d/10-double-lowmem.conf` | PostgreSQL tuning for 1 GB RAM | root |
| `~/double-demo-logins.txt` | Demo logins, if `--demo` was used | ubuntu 600 |

**Databases:** `double` is production. The services reach it over the local socket as the
`double` system user (peer authentication, so no database password exists in production).
`double_dev` is for development (the checkout's `backend/.env`); `double_test` is for pytest.

**Users:** the API, the jobs and backups run as `double`, a system user with no login shell. The
API's systemd sandbox lets it write only to `/var/lib/double/uploads`. Code is owned by `ubuntu`,
the deploy user, so the running app cannot modify itself.

## First-time setup

Before you start, in the Oracle Cloud console: the subnet's security list (or the instance's
network security group) needs **ingress rules for TCP 80 and 443 from 0.0.0.0/0**. The server also
needs the domain's certificate first: see [HTTPS](#https) → A new server.

```bash
cd ~/projects/double-app
deploy/scripts/bootstrap_server.sh --demo     # --demo is optional
```

`bootstrap_server.sh` is idempotent: every step checks first, so it is safe to re-run. It:

1. installs packages if missing (PostgreSQL 16, Nginx, build tools, iptables-persistent, rsync,
   Node.js 22 from NodeSource, uv);
2. applies the low-memory PostgreSQL tuning and creates the `double` role and database;
3. creates the `double` system user and the directories above;
4. writes `/opt/double/backend/.env` with new random `SECRET_KEY` and `HASH_SECRET`, but only if
   it does not exist (the address is `DOMAIN` in `lib.sh`, or pass `--public-host HOST`);
5. installs the systemd units, the Nginx site (replacing Nginx's default page) and `double-manage`;
6. runs the first deploy (below), then enables the verification and backup timers;
7. opens ports 80 and 443 in iptables just before Oracle's REJECT rule and saves them with
   `netfilter-persistent` (UFW is not used: it conflicts with Oracle's rules);
8. with `--demo`, creates the demo accounts and prints their logins once. They are saved to
   `~/double-demo-logins.txt` (chmod 600).

## Deploying an update

```bash
cd ~/projects/double-app
deploy/scripts/deploy.sh             # git pull, then deploy
deploy/scripts/deploy.sh --no-pull   # deploy the checkout as it is
cat /opt/double/DEPLOYED             # what is running
```

`deploy.sh` runs these steps in order:
1. syncs `backend/` to `/opt/double/backend`, keeping the `.env` and `.venv`;
2. installs the locked dependencies (`uv sync --frozen --no-dev`);
3. refreshes the systemd units and Nginx config if they changed (`nginx -t` first);
4. runs `alembic upgrade head` and `seed`;
5. **restarts the API**;
6. builds the frontend (`npm ci` only when the lockfile changed);
7. publishes new assets before `index.html`;
8. checks `/api/health` through Nginx over HTTPS, certificate included.

The API restarts right after the migrations, so old code never runs against the new schema for
long. The restart takes about 4 seconds. Meanwhile the API answers with a JSON 503 ("NextBanyan is
restarting"), and the app shows its normal error state with "Try again". Old asset files stay for
7 days. A tab left open across a deploy then shows "NextBanyan has been updated" with a reload button
instead of breaking.

If a deploy fails, the script stops with the reason. The site keeps serving whatever was last
published. Fix the cause and run it again.

## Everyday operations

| Task | Command |
|---|---|
| Is it up? | `curl https://nextbanyan.in/api/health` from your computer → `{"status":"ok","db":"ok"}` |
| Same, on the server | `curl --resolve nextbanyan.in:443:127.0.0.1 https://nextbanyan.in/api/health` |
| Service status | `systemctl status double-api` · `systemctl list-timers 'double-*'` |
| Follow API logs | `journalctl -u double-api -f` |
| Recent errors | `journalctl -u double-api -p warning --since today` |
| Verification job runs | `journalctl -u double-verify -n 20` |
| Nginx logs | `/var/log/nginx/access.log`, `/var/log/nginx/error.log` |
| Restart the API | `sudo systemctl restart double-api` |
| Reload Nginx | `sudo nginx -t && sudo systemctl reload nginx` |
| Create a NextBanyan admin | `double-manage create-admin` (asks for a password) |
| Run verification now | `double-manage verify` (or `sudo systemctl start double-verify`) |
| Migration status | `double-manage alembic current` |
| Database shell | `cd / && sudo -u double psql double` |
| Edit production settings | `sudoedit /opt/double/backend/.env`, then restart the API |
| Help someone who forgot their password | Admin → Accounts → their name → "Create link". For an admin who can't log in: `double-manage reset-link --email them@example.com` |
| Is everything working? | Admin → System: hourly job, backups, disk, memory, connections |
| Turn on email, WhatsApp… | [`CONNECTIONS.md`](CONNECTIONS.md) |

Once email is set up, "Forgot password?" emails the link itself. Until then admins get a note in the
app and create the one-time link (valid 60 minutes) on the account's page. Check that the person
asking really owns the account: whoever has the link can take it over. Links are never logged.

## Backups and restore

`double-backup.timer` runs nightly at 02:30 IST (21:00 UTC). It writes
`/var/backups/double/double-<UTC stamp>.dump` (`pg_dump` custom format) and
`uploads-<stamp>.tar.gz`, and deletes files older than 7 days.

```bash
sudo systemctl start double-backup          # back up now
sudo ls -lh /var/backups/double             # list backups
journalctl -u double-backup -n 5            # last result
```

The backups sit on the same disk as the database. Copy them off the server regularly, for
example from your computer:

```bash
ssh ubuntu@140.245.203.219 'sudo cat /var/backups/double/double-<stamp>.dump' > double-<stamp>.dump
```

**Check a backup without touching production.** This was done in Phase 7: row counts matched.

```bash
cd /
sudo -u postgres createdb -O double double_restore_check
sudo -u double pg_restore --no-owner -d double_restore_check /var/backups/double/double-<stamp>.dump
sudo -u double psql -d double_restore_check -c 'select count(*) from users'
sudo -u postgres dropdb double_restore_check
```

**Restore production from a backup.** This replaces current data, so take a fresh backup first:

```bash
sudo systemctl start double-backup                       # safety copy of the current state
sudo systemctl stop double-api double-verify.timer
cd / && sudo -u double pg_restore --clean --if-exists --no-owner -d double \
    /var/backups/double/double-<stamp>.dump
sudo tar -C /var/lib/double -xzf /var/backups/double/uploads-<stamp>.tar.gz
sudo systemctl start double-api double-verify.timer
curl --resolve nextbanyan.in:443:127.0.0.1 https://nextbanyan.in/api/health
```

## Demo accounts

`bootstrap_server.sh --demo` creates an admin, the owner of "Café Mocha" (branch in Chandanagar,
Hyderabad), a cashier at that branch and five verified Hyderabad food and lifestyle influencers.
They have realistic audience data and no campaigns. Passwords are random. They are printed once
and kept in `~/double-demo-logins.txt` (`cat` it to see them). To recreate them elsewhere, run
`double-manage demo --logins-file /var/lib/double/demo-logins.txt`. Add `--launch` for the Launch
Campaigns demo (a film studio and eight Telugu pages; with `--with-activity`, a running movie
campaign); its logins go to the same folder with `-launch` in the file name.

Before real customers use the site, create your own admin (`double-manage create-admin`), then
switch the demo accounts off. Inactive users cannot log in, and their sessions stop working:

```bash
cd / && sudo -u double psql double -c \
  "update users set is_active = false where email like '%@demo.example.com' or email like '%@cafemocha.example.com' or email like '%@sunrisepictures.example.com'"
```

## Firewall

Oracle's Ubuntu image ships iptables rules that reject everything except SSH. The bootstrap
inserts `ACCEPT` rules for TCP 80 and 443 just before the `REJECT` rule and saves them
(`/etc/iptables/rules.v4`, restored at boot by `netfilter-persistent`).

```bash
sudo iptables -L INPUT -n -v --line-numbers   # 22, 80, 443 accepted before REJECT; pkts counts traffic
```

If the health check works on the server (Everyday operations) but the site does not load from outside, the Oracle
security list or network security group is not letting ports 80/443 in. The VM cannot reach its
own public IP, so test from another machine.

## Memory (1 GB RAM)

- PostgreSQL: `shared_buffers=64MB`, `max_connections=20`, `work_mem=2MB`,
  `maintenance_work_mem=32MB`.
- API: **one** Uvicorn worker. The brief allows two, but one keeps slowapi's in-memory rate
  limits exact and saves about 90 MB. Sync endpoints still run concurrently in a thread pool. The
  unit caps memory at 300 MB (soft) and 400 MB (hard).
- Frontend builds use `NODE_OPTIONS=--max-old-space-size=1024`. Don't run a build and the test
  suite at the same time.
- If something is killed: `journalctl -k | grep -i oom` and `free -m`. Swap is 4 GB.

## Security notes

- Secrets live only in `/opt/double/backend/.env` (600, owned by `double`), never in Git.
- Rotating `SECRET_KEY` signs everyone out, and creators have to connect Instagram again. Rotating
  `HASH_SECRET` resets duplicate-phone detection for existing codes.
- Nginx sends a strict Content-Security-Policy, `X-Frame-Options: DENY`, `nosniff`, a referrer
  policy, a permissions policy (camera only for this site, used by the QR scanner) and COOP. It
  limits `/api` to 20 requests/s per IP (burst 40) and request bodies to 6 MB; the app allows
  5 MB uploads. Hidden files (`.env`, `.git`) are never served.
- Nginx sets `X-Forwarded-For` to the real client address, and Uvicorn trusts it only from
  127.0.0.1. Per-IP limits (5 codes per hour, logins) therefore cannot be dodged with a forged
  header.
- `/api/docs` is visible to admins only (`DOCS_MODE=admin`). Its scripts come from a public CDN,
  pinned to an exact version and fingerprint in `app/main.py`; a new version needs both updated.
- Browsers remember for 180 days to use HTTPS only (`Strict-Transport-Security`), so keep the
  certificate renewing.
- Cookies are `HttpOnly` and `SameSite=Lax`. They are also `Secure` in production
  (`COOKIE_SECURE=true`), so signing in works only over HTTPS.
- Nginx accepts TLS 1.2 and 1.3 only.

## CI/CD (GitHub Actions)

`.github/workflows/ci.yml` runs on every push and pull request:

- **Backend:** ruff (lint + format), `alembic upgrade head` + `alembic check` (the models and the
  migrations agree), then pytest against a PostgreSQL 16 service.
- **Frontend:** `npm ci`, typecheck, lint, build.
- **Deploy scripts:** shellcheck.

**Deploying from GitHub is manual.** Go to Actions → CI → Run workflow, pick branch `main` and
leave "Deploy to the server" ticked. Once the checks pass, the `deploy` job SSHes into the server
and runs `deploy/scripts/deploy.sh`, which pulls the latest `main` and deploys it. A push while a
deploy runs never cancels it, and two deploys never overlap. The server therefore needs
read access to the repo (the GitHub deploy key in `docs/PLAN.md` → Pending manual steps).

### One-time setup: a deploy-only SSH key and four secrets

1. **Create the key on your own computer** (not on the server):

   ```bash
   ssh-keygen -t ed25519 -N "" -C "github-actions-deploy" -f double_deploy_key
   ```

2. **Allow that key to run `deploy.sh` and nothing else.** A forced command means no shell, no
   port forwarding and no other commands:

   ```bash
   printf 'restrict,command="/home/ubuntu/projects/double-app/deploy/scripts/deploy.sh" %s\n' \
       "$(cat double_deploy_key.pub)" | ssh ubuntu@140.245.203.219 'cat >> ~/.ssh/authorized_keys'
   ```

   Alternatively, paste the one-line `double_deploy_key.pub` into Claude Code on the server and
   ask for it to be added with this restriction. The public half is not secret.

3. **Add the repository secrets** (GitHub → repo → Settings → Secrets and variables → Actions →
   New repository secret):

   | Secret | Value |
   |---|---|
   | `DEPLOY_HOST` | `140.245.203.219` (or `nextbanyan.in`) |
   | `DEPLOY_USER` | `ubuntu` |
   | `DEPLOY_SSH_KEY` | Everything in `double_deploy_key` (the private key, with its BEGIN/END lines) |
   | `DEPLOY_KNOWN_HOSTS` (optional, recommended) | `140.245.203.219 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAILmHmDUfwOu8xSSMufdkLJMAAebi3lAcrOPS9DVvHpcx` |

   `DEPLOY_KNOWN_HOSTS` pins the server's SSH host key (fingerprint
   `SHA256:IK2Hek4nEBgrxldMNkrTVJAOGxjb1CHBgE8VxbIitrc`), so the workflow can't be tricked into
   deploying to another machine. Without it, the job trusts whatever key `ssh-keyscan` returns
   and logs a warning. If `DEPLOY_HOST` is the domain, start this line with the domain
   instead of the IP.

4. Delete `double_deploy_key` from your computer, or keep it in a password manager. To revoke the
   key, delete its line (comment `github-actions-deploy`) from `~/.ssh/authorized_keys` on the
   server.

## HTTPS

The domain is `nextbanyan.in`. Its DNS has two `A` records, `@` and `www`, both pointing to
140.245.203.219. One Let's Encrypt certificate covers both names.

- **Nginx** (`deploy/nginx/double.conf`) holds the whole HTTPS setup, so a deploy never undoes it.
  Certbot only renews the certificate files (`certonly`); it does not edit the Nginx config.
- **Renewal is automatic.** `certbot.timer` checks twice a day, renews about 30 days before expiry
  and reloads Nginx. Let's Encrypt checks `http://<name>/.well-known/acme-challenge/`, served from
  `/var/www/html`, so port 80 must stay open.
- The Let's Encrypt account has no email address, so nobody is told if renewal fails. Check
  now and then:

```bash
sudo certbot certificates        # expiry date
sudo certbot renew --dry-run     # test renewal
systemctl list-timers certbot.timer
```

**Changing the domain:** point its DNS here and get its certificate (command below). Then change the
name in `deploy/nginx/double.conf` and `DOMAIN` in `deploy/scripts/lib.sh`, change `PUBLIC_BASE_URL`
and `CORS_ORIGINS` in the production `.env`, and deploy.

**A new server:** Nginx cannot start this config without the certificate, so get it before running
`bootstrap_server.sh`. Point the DNS at the new server, then:

```bash
sudo apt-get update && sudo apt-get install -y nginx certbot
sudo iptables -I INPUT -p tcp -m state --state NEW -m tcp --dport 80 -j ACCEPT
sudo certbot certonly --webroot -w /var/www/html -d nextbanyan.in -d www.nextbanyan.in \
    --deploy-hook "systemctl reload nginx"
```

## Troubleshooting

| Symptom | Look at |
|---|---|
| JSON 503 "NextBanyan is restarting" for more than a few seconds | `systemctl status double-api`, `journalctl -u double-api -n 100` |
| `/api/health` says `"db":"error"` | `systemctl status postgresql`, `journalctl -u postgresql -n 50` |
| Works on the server, not from outside | Oracle security list / NSG (80, 443); `sudo iptables -L INPUT -n` |
| 413 "That file is too big" | Upload over 5 MB (Nginx stops bodies over 6 MB) |
| Deploy stops at `npm ci` | `package-lock.json` out of sync: run `npm install --package-lock-only` in `frontend/`, review, commit |
| Verification seems stuck | `systemctl list-timers double-verify.timer`, `journalctl -u double-verify` |
