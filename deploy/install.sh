#!/bin/bash
set -euo pipefail

APP_DIR="/opt/tracker-bot"
SERVICE="tracker-bot.service"

echo "==> Python & venv"
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3 python3-venv python3-pip

cd "$APP_DIR"
python3 -m venv .venv
.venv/bin/pip install --upgrade pip -q
.venv/bin/pip install -r requirements.txt -q

echo "==> systemd"
cp deploy/tracker-bot.service /etc/systemd/system/$SERVICE
systemctl daemon-reload
systemctl enable $SERVICE
systemctl restart $SERVICE

echo "==> firewall (SSH + webhook)"
if command -v ufw >/dev/null 2>&1; then
  ufw allow OpenSSH || true
  ufw allow 8080/tcp || true
  ufw --force enable || true
fi

sleep 2
systemctl --no-pager status $SERVICE || true
curl -sf http://127.0.0.1:8080/health && echo " health OK" || echo " health check pending..."
