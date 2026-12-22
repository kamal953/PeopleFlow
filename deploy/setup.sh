#!/usr/bin/env bash
# PeopleFlow server setup for Ubuntu 24.04 or newer (EC2). Safe to re-run for redeploys.
#
#   sudo bash /opt/peopleflow/deploy/setup.sh <public-host-or-ip> [--reseed]
#
# Expects the project unpacked in /opt/peopleflow with a prebuilt
# frontend/dist (built locally with VITE_API_URL=/ so the browser calls the
# API on the same origin through nginx).
#
# - Creates /opt/peopleflow/.env once, with freshly generated secrets
#   (mode 600, owned by the service user). Secrets are never printed.
# - PostgreSQL runs in Docker bound to 127.0.0.1:5433; the API listens on
#   127.0.0.1:8000 under systemd; nginx serves the frontend on port 80.
# - Demo data is seeded on the first run only, or again with --reseed.
set -euo pipefail

APP=/opt/peopleflow
HOST="${1:?usage: setup.sh <public-host-or-ip> [--reseed]}"
RESEED="${2:-}"
SVC=peopleflow

# Small instances (1 GB) need swap so pip and PostgreSQL are not OOM-killed.
if [ "$(swapon --show | wc -l)" -eq 0 ] && [ "$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo)" -lt 1800 ]; then
  fallocate -l 1G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile >/dev/null
  swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
  echo "Added 1 GB swap."
fi

export DEBIAN_FRONTEND=noninteractive
apt-get update -y -q
apt-get install -y -q docker.io docker-compose-v2 python3-venv nginx openssl curl
systemctl enable --now docker

id "$SVC" >/dev/null 2>&1 || useradd --system --create-home --shell /usr/sbin/nologin "$SVC"
usermod -aG docker "$SVC"

if [ ! -f "$APP/.env" ]; then
  PG_PASSWORD="$(openssl rand -hex 24)"
  cat > "$APP/.env" <<EOF
POSTGRES_PASSWORD=$PG_PASSWORD
DATABASE_URL=postgresql+psycopg://peopleflow:$PG_PASSWORD@127.0.0.1:5433/peopleflow
JWT_SECRET=$(openssl rand -hex 32)
CORS_ORIGIN=http://$HOST
SEED_PASSWORD=$(openssl rand -hex 8)
VITE_API_URL=/
EOF
  echo "Created $APP/.env with generated secrets."
fi
chown -R "$SVC:$SVC" "$APP"
# An archive made on Windows can carry read-only directories; normalise modes.
find "$APP" -type d -exec chmod 755 {} +
find "$APP" -type f -exec chmod u+rw,go+r,go-w {} +
chmod 600 "$APP/.env"

cd "$APP"
sudo -u "$SVC" docker compose up -d --wait db

sudo -u "$SVC" python3 -m venv backend/.venv
sudo -u "$SVC" backend/.venv/bin/pip install -q --disable-pip-version-check -r backend/requirements.txt

cd "$APP/backend"
sudo -u "$SVC" .venv/bin/alembic upgrade head
if [ ! -f "$APP/.seeded" ] || [ "$RESEED" = "--reseed" ]; then
  sudo -u "$SVC" .venv/bin/python -m app.seed >/dev/null
  touch "$APP/.seeded"
  echo "Seeded demo data (Sample data)."
fi

cp "$APP/deploy/peopleflow-api.service" /etc/systemd/system/peopleflow-api.service
systemctl daemon-reload
systemctl enable peopleflow-api >/dev/null
systemctl restart peopleflow-api

cp "$APP/deploy/nginx-peopleflow.conf" /etc/nginx/sites-available/peopleflow
ln -sf /etc/nginx/sites-available/peopleflow /etc/nginx/sites-enabled/peopleflow
rm -f /etc/nginx/sites-enabled/default
nginx -t -q
systemctl reload nginx

for _ in $(seq 1 20); do
  if curl -fsS http://127.0.0.1/health >/dev/null 2>&1; then break; fi
  sleep 1
done
echo "Local health check: $(curl -fsS http://127.0.0.1/health)"
