#!/usr/bin/env bash
# Первичная настройка сервера (Hetzner, Ubuntu 22.04/24.04). Запускать от root:
#   ssh root@SERVER_IP 'bash -s -- "PUBKEY"' < deploy/setup-server.sh
# где PUBKEY — содержимое публичного ключа CI (deploy_key.pub) в кавычках.
set -euo pipefail

CI_PUBKEY="${1:-}"

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get -y upgrade
apt-get install -y python3 python3-venv python3-pip git rsync sqlite3 ufw

# Отдельный непривилегированный пользователь для приложения и деплоя.
if ! id -u deploy >/dev/null 2>&1; then
    useradd -m -s /bin/bash deploy
fi
mkdir -p /opt/jav-kb/app /opt/jav-kb/data
chown -R deploy:deploy /opt/jav-kb

# Lingering: systemd --user юниты (таймер парсера) работают без активной сессии.
loginctl enable-linger deploy

# SSH-ключ CI для деплоя.
if [ -n "$CI_PUBKEY" ]; then
    install -d -m 700 -o deploy -g deploy /home/deploy/.ssh
    touch /home/deploy/.ssh/authorized_keys
    grep -qF "$CI_PUBKEY" /home/deploy/.ssh/authorized_keys \
        || echo "$CI_PUBKEY" >> /home/deploy/.ssh/authorized_keys
    chmod 600 /home/deploy/.ssh/authorized_keys
    chown deploy:deploy /home/deploy/.ssh/authorized_keys
    echo "CI-ключ добавлен для пользователя deploy."
else
    echo "ВНИМАНИЕ: публичный ключ CI не передан — добавьте его в"
    echo "/home/deploy/.ssh/authorized_keys вручную."
fi

# Firewall: только SSH.
ufw allow OpenSSH
ufw --force enable

echo
echo "Готово. Дальше: добавьте секреты в GitHub и запушьте — CI задеплоит код."
