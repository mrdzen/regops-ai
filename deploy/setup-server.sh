#!/usr/bin/env bash
# One-time setup of the server that runs the production stack (SPEC-007, Phase 2). Ubuntu 24.04, run as root; safe to
# run again. The argument is the public half of the deploy key (the `deploy` job in CI holds the private half):
#   ssh root@<server> 'bash -s' -- "'$(cat deploy_key.pub)'" < deploy/setup-server.sh
# Afterwards the product owner adds the origin certificate and the remaining secrets; see docs/DEPLOYMENT.md.
set -euo pipefail
DEPLOY_KEY="${1:?usage: setup-server.sh '<deploy public key>'}"
export DEBIAN_FRONTEND=noninteractive

# Docker Engine and the Compose plugin, from Docker's own repository.
if ! command -v docker >/dev/null; then
  apt-get update -q
  apt-get install -y -q ca-certificates curl
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc]" \
    "https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
    >/etc/apt/sources.list.d/docker.list
  apt-get update -q
  apt-get install -y -q docker-ce docker-ce-cli containerd.io docker-compose-plugin
fi

# 2 GB of swap: the stack's memory ceilings add up to more than the server's RAM on purpose.
if ! swapon --show | grep -q .; then
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile >/dev/null
  swapon /swapfile
  echo "/swapfile none swap sw 0 0" >>/etc/fstab
fi

# The firewall: SSH and HTTPS only. Cloudflare reaches the server on 443; nothing listens on 80.
ufw allow 22/tcp >/dev/null
ufw allow 443/tcp >/dev/null
ufw --force enable >/dev/null

# The user the deploy job logs in as: Docker and the stack folder, no sudo.
id deploy >/dev/null 2>&1 || useradd --create-home --shell /bin/bash deploy
usermod -aG docker deploy
install -d -m 700 -o deploy -g deploy /home/deploy/.ssh
echo "$DEPLOY_KEY" >/home/deploy/.ssh/authorized_keys
chown deploy:deploy /home/deploy/.ssh/authorized_keys
chmod 600 /home/deploy/.ssh/authorized_keys

# The stack folder, and the folder of the Cloudflare origin certificate (origin.pem, origin.key).
install -d -m 750 -o deploy -g deploy /srv/regops
install -d -m 700 /etc/regops/tls

# The secrets file. The two generated values are never printed; the empty ones are filled in by the product owner.
# The deploy job adds IMAGE_TAG, the version the stack runs.
if [ ! -f /srv/regops/.env ]; then
  umask 077
  cat >/srv/regops/.env <<ENV
COMPOSE_FILE=compose.prod.yml
POSTGRES_PASSWORD=$(openssl rand -hex 24)
COOKIE_SECRET=$(openssl rand -hex 32)
EDGAR_IDENTITY=
OPENAI_API_KEY=
LLM_MODEL=
LLM_PRICE_IN_PER_MTOK=
LLM_PRICE_OUT_PER_MTOK=
ENV
  chown deploy:deploy /srv/regops/.env
fi

echo "--- result"
docker --version
docker compose version
swapon --show --noheadings
ufw status | sed -n '1,8p'
id deploy
ls -l /srv/regops/.env
sshd -T | grep -E '^(passwordauthentication|permitrootlogin) '
