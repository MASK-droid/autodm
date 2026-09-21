#!/bin/bash
# ============================================================
#  InstaAutoDM Studio — Clean Re-Deployment Script
# ============================================================
#  Usage: sudo bash deploy/redeploy.sh
# ============================================================

set -e

echo ""
echo "=========================================="
echo "  InstaAutoDM Studio — Clean Re-Deploy"
echo "=========================================="
echo ""

APP_DIR="/home/ubuntu/autodm/autodm"
if [ ! -d "$APP_DIR" ]; then
    SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    APP_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
fi

# Detect VENV (/home/ubuntu/autodm/venv or $APP_DIR/venv)
if [ -d "/home/ubuntu/autodm/venv" ]; then
    VENV_DIR="/home/ubuntu/autodm/venv"
elif [ -d "$APP_DIR/venv" ]; then
    VENV_DIR="$APP_DIR/venv"
else
    VENV_DIR="/home/ubuntu/autodm/venv"
    python3 -m venv "$VENV_DIR"
fi

APP_USER="ubuntu"
if [ ! id "$APP_USER" &>/dev/null ]; then
    APP_USER="$(whoami)"
fi

# 1. Pull latest code
echo "[1/5] Pulling latest git updates in $APP_DIR..."
cd "$APP_DIR"
git pull origin main || git pull

# 2. Link $APP_DIR/venv to $VENV_DIR so both paths work interchangeably
if [ "$VENV_DIR" != "$APP_DIR/venv" ]; then
    ln -sfn "$VENV_DIR" "$APP_DIR/venv"
fi

# 3. Install all python requirements into the active venv
echo "[2/5] Installing all dependencies into $VENV_DIR..."
"$VENV_DIR/bin/pip" install --upgrade pip
"$VENV_DIR/bin/pip" install -r "$APP_DIR/requirements.txt"
"$VENV_DIR/bin/pip" install selenium psycopg2-binary gunicorn

# 4. Check & Initialize PostgreSQL DB
echo "[3/5] Verifying PostgreSQL database..."
"$VENV_DIR/bin/python3" "$APP_DIR/init_postgres.py" || true

# 5. Refresh systemd service file
echo "[4/5] Updating systemd service config..."
cat <<EOF > /etc/systemd/system/autodm.service
[Unit]
Description=InstaAutoDM Studio - Instagram Auto Reply & DM Engine
After=network.target postgresql.service
Wants=postgresql.service

[Service]
Type=simple
User=$APP_USER
Group=$APP_USER
WorkingDirectory=$APP_DIR
EnvironmentFile=$APP_DIR/.env
ExecStart=$VENV_DIR/bin/gunicorn wsgi:app \\
    --bind 127.0.0.1:5000 \\
    --workers 2 \\
    --timeout 120 \\
    --access-logfile /var/log/autodm/access.log \\
    --error-logfile /var/log/autodm/error.log
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl restart autodm
echo "  Service autodm restarted successfully!"

# 6. Reload Nginx
echo "[5/5] Reloading Nginx..."
nginx -t && systemctl reload nginx

echo ""
echo "=========================================="
echo "  ✅ Re-deployment complete!"
echo "  Live URL : https://autodm.dropflick.in"
echo "  Status   : sudo systemctl status autodm"
echo "=========================================="
echo ""
