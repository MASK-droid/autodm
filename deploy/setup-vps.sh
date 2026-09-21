#!/bin/bash
# ============================================================
#  InstaAutoDM Studio — VPS Deployment Script (Ubuntu/Debian)
# ============================================================
#  Usage:  sudo bash deploy/setup-vps.sh
#     or:  sudo bash deploy/setup-vps.sh /home/ubuntu/autodm/autodm
# ============================================================

set -e

# ----- 0. Dynamic Path & User Detection -----
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DETECTED_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

# Priority: 1) Passed argument, 2) Detected project dir if app.py exists, 3) /home/ubuntu/autodm/autodm
if [ -n "$1" ]; then
    APP_DIR="$1"
elif [ -d "$DETECTED_DIR" ] && [ -f "$DETECTED_DIR/app.py" ]; then
    APP_DIR="$DETECTED_DIR"
else
    APP_DIR="/home/ubuntu/autodm/autodm"
fi

# Detect application user (e.g. ubuntu, or current non-root user)
if [ -d "$APP_DIR" ]; then
    DIR_OWNER=$(stat -c '%U' "$APP_DIR" 2>/dev/null || echo "")
fi

if [ -n "$DIR_OWNER" ] && [ "$DIR_OWNER" != "root" ]; then
    APP_USER="$DIR_OWNER"
elif [ -n "$SUDO_USER" ] && [ "$SUDO_USER" != "root" ]; then
    APP_USER="$SUDO_USER"
elif id "ubuntu" &>/dev/null; then
    APP_USER="ubuntu"
else
    APP_USER="root"
fi

DB_NAME="autodm_db"
DB_USER="postgres"
DB_PASS="12345678"
DOMAIN=""  # Optional: e.g. "autodm.yourdomain.com"

echo ""
echo "============================================"
echo "  InstaAutoDM Studio — VPS Setup"
echo "============================================"
echo "  Target Directory : $APP_DIR"
echo "  App User         : $APP_USER"
echo "  Database         : $DB_NAME ($DB_USER)"
echo "============================================"
echo ""

# ----- 1. System packages -----
echo "[1/7] Installing required system packages..."
apt update -y
apt install -y python3 python3-pip python3-venv \
    postgresql postgresql-contrib \
    nginx certbot python3-certbot-nginx \
    git curl ufw

# Ensure target directory exists
mkdir -p "$APP_DIR"

# ----- 2. Set Directory Permissions -----
echo "[2/7] Configuring folder permissions..."
chown -R "$APP_USER:$APP_USER" "$APP_DIR"
# Ensure Nginx/Gunicorn have access if nested in /home/ubuntu
if [[ "$APP_DIR" =~ ^/home/([^/]+) ]]; then
    HOMEDIR="/home/${BASH_REMATCH[1]}"
    chmod 755 "$HOMEDIR" 2>/dev/null || true
fi

# ----- 3. Python Virtual Environment -----
# Auto-detect existing venv at parent or project folder
if [ -d "/home/ubuntu/autodm/venv" ]; then
    VENV_DIR="/home/ubuntu/autodm/venv"
elif [ -d "$APP_DIR/venv" ]; then
    VENV_DIR="$APP_DIR/venv"
else
    VENV_DIR="$APP_DIR/venv"
fi

echo "[3/7] Setting up Python virtual environment in $VENV_DIR..."
if [ ! -d "$VENV_DIR" ]; then
    sudo -u "$APP_USER" python3 -m venv "$VENV_DIR"
fi

# Ensure symlink so both $APP_DIR/venv and /home/ubuntu/autodm/venv work
if [ "$VENV_DIR" != "$APP_DIR/venv" ]; then
    ln -sfn "$VENV_DIR" "$APP_DIR/venv"
fi

sudo -u "$APP_USER" "$VENV_DIR/bin/pip" install --upgrade pip
if [ -f "$APP_DIR/requirements.txt" ]; then
    sudo -u "$APP_USER" "$VENV_DIR/bin/pip" install -r "$APP_DIR/requirements.txt"
fi
sudo -u "$APP_USER" "$VENV_DIR/bin/pip" install selenium psycopg2-binary gunicorn

# ----- 4. PostgreSQL Setup -----
echo "[4/7] Setting up PostgreSQL database & user..."
systemctl enable postgresql
systemctl start postgresql

# Set postgres user password to 12345678
sudo -u postgres psql -c "ALTER USER postgres PASSWORD '$DB_PASS';" 2>/dev/null || true

# Create database autodm_db if not exists
sudo -u postgres psql -tc "SELECT 1 FROM pg_database WHERE datname='$DB_NAME'" | grep -q 1 || \
    sudo -u postgres psql -c "CREATE DATABASE $DB_NAME OWNER $DB_USER;" 2>/dev/null || true

# Ensure .env exists in project folder
if [ ! -f "$APP_DIR/.env" ]; then
    if [ -f "$APP_DIR/.env.production" ]; then
        cp "$APP_DIR/.env.production" "$APP_DIR/.env"
    elif [ -f "$APP_DIR/.env.example" ]; then
        cp "$APP_DIR/.env.example" "$APP_DIR/.env"
    else
        touch "$APP_DIR/.env"
    fi
fi

# Ensure correct DB parameters in .env
sed -i "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$DB_PASS|" "$APP_DIR/.env" 2>/dev/null || true
sed -i "s|^POSTGRES_USER=.*|POSTGRES_USER=$DB_USER|" "$APP_DIR/.env" 2>/dev/null || true
sed -i "s|^POSTGRES_DB=.*|POSTGRES_DB=$DB_NAME|" "$APP_DIR/.env" 2>/dev/null || true
sed -i "s|^POSTGRES_HOST=.*|POSTGRES_HOST=localhost|" "$APP_DIR/.env" 2>/dev/null || true
sed -i "s|^POSTGRES_PORT=.*|POSTGRES_PORT=5432|" "$APP_DIR/.env" 2>/dev/null || true
sed -i "s|^DATABASE_URL=.*|DATABASE_URL=postgresql://$DB_USER:$DB_PASS@localhost:5432/$DB_NAME|" "$APP_DIR/.env" 2>/dev/null || true

chown "$APP_USER:$APP_USER" "$APP_DIR/.env"
chmod 600 "$APP_DIR/.env"

# Run init_postgres.py to create schemas and tables
if [ -f "$APP_DIR/init_postgres.py" ]; then
    echo "  Running database initialization..."
    sudo -u "$APP_USER" "$VENV_DIR/bin/python3" "$APP_DIR/init_postgres.py" || true
fi

# ----- 5. Log Directory -----
echo "[5/7] Creating log directory at /var/log/autodm..."
mkdir -p /var/log/autodm
chown -R "$APP_USER:$APP_USER" /var/log/autodm

# ----- 6. Systemd Service -----
echo "[6/7] Installing dynamic systemd service (autodm.service)..."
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
systemctl enable autodm
systemctl restart autodm
echo "  Service autodm installed and started!"

# ----- 7. Nginx Reverse Proxy -----
echo "[7/7] Configuring Nginx..."
cat <<EOF > /etc/nginx/sites-available/autodm
server {
    listen 80;
    server_name YOUR_DOMAIN_OR_IP;

    location / {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;

        proxy_http_version 1.1;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection "upgrade";
    }

    location /static/ {
        alias $APP_DIR/static/;
        expires 7d;
        access_log off;
    }
}
EOF

# Replace server_name with domain or public IP
if [ -n "$DOMAIN" ]; then
    sed -i "s|YOUR_DOMAIN_OR_IP|$DOMAIN|g" /etc/nginx/sites-available/autodm
else
    PUBLIC_IP=$(curl -s ifconfig.me 2>/dev/null || echo "_")
    sed -i "s|YOUR_DOMAIN_OR_IP|$PUBLIC_IP|g" /etc/nginx/sites-available/autodm
fi

ln -sf /etc/nginx/sites-available/autodm /etc/nginx/sites-enabled/
rm -f /etc/nginx/sites-enabled/default

nginx -t && systemctl restart nginx

# Firewall setup
ufw allow 22/tcp    # SSH
ufw allow 80/tcp    # HTTP
ufw allow 443/tcp   # HTTPS
ufw --force enable 2>/dev/null || true

echo ""
echo "============================================"
echo "  ✅ Deployment Complete!"
echo "============================================"
echo "  App URL     : http://$(curl -s ifconfig.me 2>/dev/null || echo 'YOUR_SERVER_IP')"
echo "  App Dir     : $APP_DIR"
echo "  Service     : sudo systemctl status autodm"
echo "  Live Logs   : sudo journalctl -u autodm -f"
echo "============================================"
echo ""
