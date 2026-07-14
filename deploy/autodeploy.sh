#!/usr/bin/env bash
# Pull-based CD: сравнивает локальный HEAD с origin и при изменениях обновляет
# код, зависимости и systemd-юниты. Запускается таймером jav-deploy.timer
# каждые 5 минут (и один раз при установке с флагом --install).
set -euo pipefail

APP=/opt/jav-kb/app
VENV=/opt/jav-kb/venv

cd "$APP"
BRANCH="$(git rev-parse --abbrev-ref HEAD)"
git fetch --quiet origin "$BRANCH"
LOCAL="$(git rev-parse HEAD)"
REMOTE="$(git rev-parse "origin/$BRANCH")"

export XDG_RUNTIME_DIR="/run/user/$(id -u)"

if [ "$LOCAL" = "$REMOTE" ] && [ "${1:-}" != "--install" ]; then
    # Новых коммитов нет, но убеждаемся, что панель жива (self-heal).
    if systemctl --user is-active --quiet jav-ui.service; then
        exit 0
    fi
    echo "jav-ui.service не запущен — восстанавливаю"
fi

git reset --hard --quiet "origin/$BRANCH"

if [ ! -d "$VENV" ]; then
    python3 -m venv "$VENV"
fi
"$VENV/bin/pip" install --quiet --upgrade pip
"$VENV/bin/pip" install --quiet -r requirements.txt

mkdir -p ~/.config/systemd/user
cp deploy/systemd/*.service deploy/systemd/*.timer ~/.config/systemd/user/

systemctl --user daemon-reload
systemctl --user enable --now jav-sync.timer jav-deploy.timer
systemctl --user enable jav-ui.service
systemctl --user restart jav-ui.service

echo "Задеплоен коммит $(git rev-parse --short HEAD) (ветка $BRANCH)"
