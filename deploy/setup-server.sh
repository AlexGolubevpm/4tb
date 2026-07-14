#!/usr/bin/env bash
# Первичная настройка сервера (Hetzner, Ubuntu 22.04/24.04). Запускать от root.
# Рассчитан на запуск из браузерной консоли Hetzner одной вставкой:
#
#   GH_TOKEN="ВАШ_ТОКЕН"
#   curl -fsSL -H "Authorization: Bearer $GH_TOKEN" -H "Accept: application/vnd.github.raw" \
#     "https://api.github.com/repos/AlexGolubevpm/4tb/contents/deploy/setup-server.sh?ref=claude/web-scrape-metadata-kb-xzefdb" \
#     | bash -s -- "$GH_TOKEN"
#
# GH_TOKEN — fine-grained PAT c доступом только к этому репозиторию, Contents: Read-only.
set -euo pipefail

GH_TOKEN="${1:-}"
REPO="${2:-AlexGolubevpm/4tb}"
BRANCH="${3:-claude/web-scrape-metadata-kb-xzefdb}"

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get -y upgrade
apt-get install -y python3 python3-venv python3-pip git rsync sqlite3 ufw curl

# Непривилегированный пользователь для приложения.
if ! id -u deploy >/dev/null 2>&1; then
    useradd -m -s /bin/bash deploy
fi
mkdir -p /opt/jav-kb/data
chown -R deploy:deploy /opt/jav-kb

# Lingering: systemd --user юниты (таймеры) живут без активной сессии.
loginctl enable-linger deploy
sleep 3  # дать user-менеджеру systemd подняться

# Клон репозитория (pull-based CD: сервер сам обновляется из GitHub).
if [ -n "$GH_TOKEN" ]; then
    CLONE_URL="https://x-access-token:${GH_TOKEN}@github.com/${REPO}.git"
else
    CLONE_URL="https://github.com/${REPO}.git"
fi
if [ ! -d /opt/jav-kb/app/.git ]; then
    sudo -u deploy git clone --branch "$BRANCH" "$CLONE_URL" /opt/jav-kb/app
else
    echo "/opt/jav-kb/app уже существует — клон пропущен."
fi

# Firewall: SSH + веб-панель.
ufw allow OpenSSH
ufw allow 8080/tcp
ufw --force enable

# Установка venv, зависимостей и systemd-таймеров (авто-обновление + ежедневный sync).
sudo -u deploy bash /opt/jav-kb/app/deploy/autodeploy.sh --install

# Короткая команда управления парсером: jav probe / jav sync --full / jav stats
chmod +x /opt/jav-kb/app/bin/jav
ln -sf /opt/jav-kb/app/bin/jav /usr/local/bin/jav

echo
echo "Готово. Сервер будет сам подтягивать код из GitHub каждые 5 минут."
echo
IP="$(hostname -I | awk '{print $1}')"
sleep 2
echo "Веб-панель:  http://${IP}:8080"
echo "Логин: jav   Пароль:"
cat /opt/jav-kb/data/ui-password 2>/dev/null || echo "(появится после первого старта панели: cat /opt/jav-kb/data/ui-password)"
