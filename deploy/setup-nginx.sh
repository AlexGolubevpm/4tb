#!/usr/bin/env bash
# Ставит nginx как reverse-proxy: http://IP/ (порт 80) -> панель на 127.0.0.1:8080.
# Запускать от root:  bash /opt/jav-kb/app/deploy/setup-nginx.sh
set -euo pipefail

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y nginx

cat > /etc/nginx/sites-available/jav-kb <<'EOF'
server {
    listen 80 default_server;
    listen [::]:80 default_server;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_read_timeout 300;
    }
}
EOF

rm -f /etc/nginx/sites-enabled/default
ln -sf /etc/nginx/sites-available/jav-kb /etc/nginx/sites-enabled/jav-kb
nginx -t
systemctl enable --now nginx
systemctl reload nginx

ufw allow 80/tcp

echo
echo "Готово: панель доступна на  http://$(hostname -I | awk '{print $1}')/"
echo "Не забудьте правило TCP 80 в облачном файрволе Hetzner (вкладка Firewalls)."
