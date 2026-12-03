#!/usr/bin/env bash
# One-shot server setup for DMED test bot (Ubuntu/Debian, run with sudo).
#   - Mini App served by nginx at https://$DOMAIN (Let's Encrypt cert)
#   - Bot runs 24/7 as systemd service "dmed-bot"
# Safe to re-run: it updates code, deps and configs.
set -euo pipefail

DOMAIN="${DOMAIN:-dmed.help.eltiw.uz}"
REPO="${REPO:-https://github.com/aleuatdinjaksilikov/dmed_help_bot.git}"
APP_DIR=/opt/dmed_help_bot
APP_USER=dmedbot

if [ "$(id -u)" -ne 0 ]; then echo "Run with sudo: sudo bash setup.sh"; exit 1; fi

echo "==> Installing packages"
apt-get update -q
apt-get install -y -q git python3 python3-venv nginx certbot python3-certbot-nginx

echo "==> Getting code into $APP_DIR"
id "$APP_USER" >/dev/null 2>&1 || useradd --system --home "$APP_DIR" --shell /usr/sbin/nologin "$APP_USER"
if [ -d "$APP_DIR/.git" ]; then
  git -C "$APP_DIR" pull --ff-only
else
  git clone "$REPO" "$APP_DIR"
fi

echo "==> Python environment"
python3 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/pip" install -q --upgrade pip
"$APP_DIR/.venv/bin/pip" install -q -r "$APP_DIR/requirements.txt"

if [ ! -f "$APP_DIR/.env" ]; then
  echo "==> Bot token (from @BotFather). Input is hidden."
  read -rsp "BOT_TOKEN: " TOKEN; echo
  printf 'BOT_TOKEN=%s\nWEBAPP_URL=https://%s\n' "$TOKEN" "$DOMAIN" > "$APP_DIR/.env"
fi
chmod 600 "$APP_DIR/.env"
chown -R "$APP_USER:$APP_USER" "$APP_DIR"

echo "==> nginx site for $DOMAIN"
sed "s/__DOMAIN__/$DOMAIN/g" "$APP_DIR/deploy/nginx.conf" > "/etc/nginx/sites-available/dmed-bot"
ln -sf /etc/nginx/sites-available/dmed-bot /etc/nginx/sites-enabled/dmed-bot
nginx -t
systemctl reload nginx

echo "==> HTTPS certificate"
if [ ! -d "/etc/letsencrypt/live/$DOMAIN" ]; then
  certbot --nginx -d "$DOMAIN"
else
  echo "certificate already exists"
fi

echo "==> systemd service"
cp "$APP_DIR/deploy/dmed-bot.service" /etc/systemd/system/dmed-bot.service
systemctl daemon-reload
systemctl enable dmed-bot
systemctl restart dmed-bot
sleep 3
systemctl --no-pager --lines=5 status dmed-bot || true

echo
echo "Done. Mini App: https://$DOMAIN/index.html"
echo "Logs: sudo journalctl -u dmed-bot -f"
