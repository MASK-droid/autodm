#!/bin/bash
# ============================================================
#  InstaAutoDM Studio — SSL Setup for autodm.dropflick.in
# ============================================================
#  Usage: sudo bash deploy/setup-ssl.sh
# ============================================================

set -e

DOMAIN="autodm.dropflick.in"
EMAIL="admin@dropflick.in"

echo ""
echo "=================================================="
echo "  Setting up SSL (HTTPS) for $DOMAIN"
echo "=================================================="
echo ""

# 1. Ensure Certbot & Nginx plugin are installed
echo "[1/4] Checking Certbot installation..."
apt update -y
apt install -y certbot python3-certbot-nginx

# 2. Update server_name in Nginx site config
echo "[2/4] Setting Nginx domain name to $DOMAIN..."
if [ -f /etc/nginx/sites-available/autodm ]; then
    sed -i "s|server_name .*;|server_name $DOMAIN;|g" /etc/nginx/sites-available/autodm
fi

# 3. Test and reload Nginx
echo "[3/4] Testing Nginx configuration..."
nginx -t
systemctl reload nginx

# 4. Run Certbot to acquire SSL certificate
echo "[4/4] Obtaining free SSL certificate from Let's Encrypt..."
certbot --nginx -d "$DOMAIN" --agree-tos --redirect -m "$EMAIL" --no-eff-email || \
certbot --nginx -d "$DOMAIN"

echo ""
echo "=================================================="
echo "  ✅ SSL Setup Complete!"
echo "  Your site is now securely available at:"
echo "  👉 https://$DOMAIN"
echo "=================================================="
echo ""
