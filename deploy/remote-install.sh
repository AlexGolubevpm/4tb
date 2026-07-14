#!/usr/bin/env bash
# Выполняется на сервере от пользователя deploy после rsync кода (вызывается из CI).
set -euo pipefail

APP=/opt/jav-kb/app
VENV=/opt/jav-kb/venv

cd "$APP"

if [ ! -d "$VENV" ]; then
    python3 -m venv "$VENV"
fi
"$VENV/bin/pip" install --quiet --upgrade pip
"$VENV/bin/pip" install --quiet -r requirements.txt

# systemd user-юниты: ежедневный инкрементальный sync.
mkdir -p ~/.config/systemd/user
cp deploy/systemd/jav-sync.service deploy/systemd/jav-sync.timer ~/.config/systemd/user/

export XDG_RUNTIME_DIR="/run/user/$(id -u)"
systemctl --user daemon-reload
systemctl --user enable --now jav-sync.timer

echo "Деплой завершён. Таймер:"
systemctl --user list-timers jav-sync.timer --no-pager || true
