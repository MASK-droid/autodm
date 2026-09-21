#!/bin/bash
# ============================================================
#  InstaAutoDM Studio — VPS Deployment Script (Ubuntu/Debian)
# ============================================================
#  Usage:  sudo bash deploy/setup-vps.sh
# ============================================================

set -e

APP_DIR="/opt/autodm"
APP_USER="autodm"
DB_NAME="autodm_db"
DB_USER="autodm"
DOMAIN=""  # Set this to your domain, e.g. "autodm.example.com"

echo ""
echo "============================================"
echo "  InstaAutoDM Studio — VPS Setup"
echo "============================================"
echo ""

# ----- 1. System packages -----
echo "[1/8] Installing system packages..."
apt update -y
apt install -y python3 python3-pip python3-venv \
    postgresql postgresql-contrib \
    nginx certbot python3-certbot-nginx \
    git curl ufw

# ----- 2. Create app user -----
echo "[2/8] Creating application user..."
if ! id "$APP_USER" &>/dev/null; then
    useradd --system --shell /bin/bash --home-dir "$APP_DIR" --create-home "$APP_USER"
    echo "  Created user: $APP_USER"
else
    echo "  User $APP_USER already exists"
fi

# ----- 3. Copy project files -----
echo "[3/8] Copying project files to $APP_DIR..."
mkdir -p "$APP_DIR"

# Copy everything except scratch, __pycache__, .git, local db
rsync -av --exclude='scratch/' \
          --exclude='__pycache__/' \
          --exclude='.git/' \
          --exclude='autodm.db' \
          --exclude='ig_session.json' \
          --exclude='.env' \
          --exclude='deploy/' \
          ./ "$APP_DIR/"

# Copy production env template if .env doesn't exist on server
if [ ! -f "$APP_DIR/.env" ]; then
    cp "$APP_DIR/.env.production" "$APP_DIR/.env"
    echo ""
    echo "  ⚠️  IMPORTANT: Edit /opt/autodm/.env with your real secrets!"
    echo "     nano /opt/autodm/.env"
    echo ""
fi

chown -R "$APP_USER:$APP_USER" "$APP_DIR"

# ----- 4. Python virtual environment -----
echo "[4/8] Setting up Python virtual environment..."
sudo -u "$APP_USER" python3 -m venv "$APP_DIR/venv"
sudo -u "$APP_USER" "$APP_DIR/venv/bin/pip" install --upgrade pip
sudo -u "$APP_USER" "$APP_DIR/venv/bin/pip" install -r "$APP_DIR/requirements.txt"

# ----- 5. PostgreSQL database -----
echo "[5/8] Setting up PostgreSQL database..."

# Generate a random DB password
DB_PASS=$(openssl rand -hex 16)

sudo -u postgres psql -tc "SELECT 1 FROM pg_roles WHERE rolname='$DB_USER'" | grep -q 1 || \
    sudo -u postgres psql -c "CREATE USER $DB_USER WITH PASSWORD '$DB_PASS';"

sudo -u postgres psql -tc "SELECT 1 FROM pg_database WHERE datname='$DB_NAME'" | grep -q 1 || \
    sudo -u postgres psql -c "CREATE DATABASE $DB_NAME OWNER $DB_USER;"

# Update .env with actual DB credentials
sed -i "s|POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$DB_PASS|" "$APP_DIR/.env"
sed -i "s|POSTGRES_USER=.*|POSTGRES_USER=$DB_USER|" "$APP_DIR/.env"
sed -i "s|POSTGRES_DB=.*|POSTGRES_DB=$DB_NAME|" "$APP_DIR/.env"
sed -i "s|POSTGRES_HOST=.*|POSTGRES_HOST=localhost|" "$APP_DIR/.env"

# Generate a random SECRET_KEY
SECRET=$(openssl rand -hex 32)
sed -i "s|SECRET_KEY=.*|SECRET_KEY=$SECRET|" "$APP_DIR/.env"

echo "  Database: $DB_NAME (user: $DB_USER)"

# ----- 6. Log directory -----
echo "[6/8] Creating log directory..."
mkdir -p /var/log/autodm
chown "$APP_USER:$APP_USER" /var/log/autodm

# ----- 7. Systemd service -----
echo "[7/8] Installing systemd service..."
cp "$APP_DIR/deploy/autodm.service" /etc/systemd/system/autodm.service 2>/dev/null || \
    cp "deploy/autodm.service" /etc/systemd/system/autodm.service

systemctl daemon-reload
systemctl enable autodm
systemctl restart autodm

echo "  Service installed and started"

# ----- 8. Nginx reverse proxy -----
echo "[8/8] Configuring Nginx..."

cp "$APP_DIR/deploy/nginx-autodm.conf" /etc/nginx/sites-available/autodm 2>/dev/null || \
    cp "deploy/nginx-autodm.conf" /etc/nginx/sites-available/autodm

# Replace domain placeholder if provided
if [ -n "$DOMAIN" ]; then
    sed -i "s|YOUR_DOMAIN_OR_IP|$DOMAIN|g" /etc/nginx/sites-available/autodm
else
    # Use server's public IP
    PUBLIC_IP=$(curl -s ifconfig.me 2>/dev/null || echo "_")
    sed -i "s|YOUR_DOMAIN_OR_IP|$PUBLIC_IP|g" /etc/nginx/sites-available/autodm
fi

ln -sf /etc/nginx/sites-available/autodm /etc/nginx/sites-enabled/
rm -f /etc/nginx/sites-enabled/default

nginx -t && systemctl restart nginx

# ----- Firewall -----
ufw allow 22/tcp    # SSH
ufw allow 80/tcp    # HTTP
ufw allow 443/tcp   # HTTPS
ufw --force enable

echo ""
echo "============================================"
echo "  ✅ Deployment Complete!"
echo "============================================"
echo ""
echo "  App URL:     http://$(curl -s ifconfig.me 2>/dev/null || echo 'YOUR_SERVER_IP')"
echo "  App Dir:     $APP_DIR"
echo "  Logs:        /var/log/autodm/"
echo ""
echo "  NEXT STEPS:"
echo "  1. Edit secrets:       sudo nano /opt/autodm/.env"
echo "     → Change ADMIN_PASSWORD to something strong"
echo "     → Verify POSTGRES_PASSWORD was auto-generated"
echo ""
echo "  2. Restart after edits: sudo systemctl restart autodm"
echo ""
echo "  3. (Optional) Add SSL with Let's Encrypt:"
echo "     sudo certbot --nginx -d YOUR_DOMAIN"
echo ""
echo "  4. Check status:       sudo systemctl status autodm"
echo "  5. View logs:          sudo journalctl -u autodm -f"
echo ""
