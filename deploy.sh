#!/usr/bin/env bash
# Runs on the server, usually through `make up`.
# ./deploy.sh [domain]  set the server up on the first run, redeploy the checkout later;
#                       the default domain is datam.<public ip>.nip.io
# ./deploy.sh --auto    run by the systemd timer: deploy main once its CI is green
set -euo pipefail
[ "$(uname)" = Linux ] || { echo "deploy.sh runs on a Linux server. For local development: cp .env.example .env"; exit 1; }
cd "$(dirname "$(readlink -f "$0")")"
[ "$(id -u)" = 0 ] || exec sudo ./deploy.sh "$@"

BACKUPS=/var/backups/datam
DEPLOYED=.git/deployed

# Run git as the owner of the checkout, so that they can still `git pull`.
git() { HOME=$PWD runuser -u "$(stat -c %U .git)" -- git "$@"; }
hex() { od -An -N32 -tx1 /dev/urandom | tr -d ' \n'; }

exec 9>.git/deploy.lock
if [ "${1:-}" = --auto ]; then
  flock -n 9 || exit 0
  deployed=$(cat "$DEPLOYED" 2>/dev/null || true)
  git fetch -q origin main
  [ "$(git rev-parse origin/main)" != "$deployed" ] || exit 0
  repo=$(git remote get-url origin | sed -E 's#.*github\.com[:/]##; s#\.git$##')
  runs=$(curl -fsS "https://api.github.com/repos/$repo/actions/workflows/ci.yml/runs?branch=main&event=push&status=success&per_page=1")
  green=$(grep -oE '"head_sha": *"[0-9a-f]{40}"' <<<"$runs" | grep -oE '[0-9a-f]{40}')
  git merge -q --ff-only "$green"
  [ "$(git rev-parse HEAD)" != "$deployed" ] || exit 0
  exec ./deploy.sh
fi
flock 9

if [ ! -f .env ]; then
  domain=${1:-}
  if [ -z "$domain" ]; then
    ip=$(curl -4fsS https://api.ipify.org)
    domain=datam.$ip.nip.io
  fi
  (umask 077 && cat >.env <<ENV
COMPOSE_PROFILES=server
HTTP_PORT=8080
OLLAMA_URL=http://ollama:11434
DOMAIN=$domain
DEBUG=false
COOKIE_SECURE=true
SECRET_KEY=$(hex)
POSTGRES_PASSWORD=$(hex)
PGADMIN_DEFAULT_EMAIL=admin@example.com
PGADMIN_DEFAULT_PASSWORD=$(hex)
OLLAMA_MODEL=qwen3.5:2b
ENV
  )
elif [ -n "${1:-}" ]; then
  sed -i "s/^DOMAIN=.*/DOMAIN=$1/" .env
fi
domain=$(sed -n 's/^DOMAIN=//p' .env)
[ -n "$domain" ] || { echo ".env is not a production one: DOMAIN is missing"; exit 1; }

if ! command -v docker >/dev/null; then
  if grep -qE '^ID="?ol"?$' /etc/os-release; then
    # get.docker.com does not support Oracle Linux, the CentOS packages do.
    curl -fsSL https://download.docker.com/linux/centos/docker-ce.repo -o /etc/yum.repos.d/docker-ce.repo
    dnf install -qy docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
  else
    curl -fsSL https://get.docker.com | sh
  fi
  systemctl enable --now docker
fi

docker compose build

# Migrations run when the backend starts, so dump the database before that.
if [ -n "$(docker compose ps -q postgres)" ]; then
  mkdir -p -m 700 "$BACKUPS"
  dump=$BACKUPS/before-$(git rev-parse --short HEAD).dump
  if [ ! -f "$dump" ]; then
    docker compose exec -T postgres pg_dump -U datam -Fc datam >"$dump.tmp"
    mv "$dump.tmp" "$dump"
  fi
  ls -1t "$BACKUPS"/*.dump | tail -n +11 | xargs -r rm --
fi

docker compose up -d --wait --remove-orphans
docker compose exec -T frontend wget -qO /dev/null http://127.0.0.1/health
docker compose exec -T caddy caddy reload --config /etc/caddy/Caddyfile 2>/dev/null
git rev-parse HEAD >"$DEPLOYED"
docker image prune -f >/dev/null

cat >/etc/systemd/system/datam-deploy.service <<UNIT
[Unit]
Description=Deploy DATAM when main has a new green commit
After=docker.service network-online.target

[Service]
Type=oneshot
# Through bash: SELinux forbids systemd to execute files from a home directory.
ExecStart=/bin/bash "$PWD/deploy.sh" --auto
UNIT
cat >/etc/systemd/system/datam-deploy.timer <<UNIT
[Timer]
OnBootSec=2min
OnUnitInactiveSec=3min

[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable -q --now datam-deploy.timer

docker compose exec -T ollama sh -c 'ollama pull "$OLLAMA_MODEL"' >/dev/null 2>&1 \
  || echo "Warning: could not pull the Ollama model, the stylist will answer 503"
# Caddy answers here only once it has a certificate for the domain.
curl -fsS -o /dev/null -m 10 --retry 10 --retry-delay 3 --retry-all-errors \
  --resolve "$domain:443:127.0.0.1" "https://$domain/health" 2>/dev/null \
  || echo "Warning: https://$domain has no certificate yet, check the DNS A record and ports 80/443"

echo "Deployed $(git rev-parse --short HEAD)"
