# Настройка сервера Hetzner и CI/CD — по шагам

Схема: **GitHub Actions** при каждом пуше прогоняет линт и тесты, затем по SSH
заливает код на сервер (rsync) и обновляет systemd-таймер. Парсер живёт на
сервере в `/opt/jav-kb`, база — `/opt/jav-kb/data/jav.db`, ежедневный
инкрементальный sync — systemd user-timer `jav-sync.timer`.

Предполагается сервер с Ubuntu 22.04/24.04 и доступом `root@SERVER_IP` по SSH.

## Шаг 1. Сгенерировать SSH-ключ для CI (на своей машине)

```bash
ssh-keygen -t ed25519 -f deploy_key -N "" -C "github-actions-deploy"
```

Получите два файла: `deploy_key` (приватный, пойдёт в секреты GitHub) и
`deploy_key.pub` (публичный, пойдёт на сервер). В репозиторий их **не** класть.

## Шаг 2. Прогнать bootstrap-скрипт на сервере

Из корня репозитория (подставьте IP сервера):

```bash
ssh root@SERVER_IP 'bash -s -- "'"$(cat deploy_key.pub)"'"' < deploy/setup-server.sh
```

Скрипт делает:
- `apt upgrade` + установка python3/venv, git, rsync, sqlite3, ufw;
- создаёт непривилегированного пользователя `deploy` и каталоги
  `/opt/jav-kb/{app,data}`;
- включает lingering (`loginctl enable-linger deploy`), чтобы user-таймеры
  работали без активной SSH-сессии;
- добавляет публичный ключ CI в `authorized_keys` пользователя `deploy`;
- включает ufw (открыт только SSH).

Проверка: `ssh -i deploy_key deploy@SERVER_IP echo ok` должно напечатать `ok`.

## Шаг 3. Добавить секреты в GitHub

Репозиторий → **Settings → Secrets and variables → Actions → New repository secret**:

| Секрет | Значение |
|---|---|
| `SSH_PRIVATE_KEY` | содержимое файла `deploy_key` целиком (включая BEGIN/END строки) |
| `SERVER_HOST` | IP или hostname сервера |
| `SERVER_USER` | `deploy` (опционально, это значение по умолчанию) |

## Шаг 4. Запушить — CI задеплоит

Любой пуш в `main` или в рабочую ветку запускает `Deploy`:
lint + tests → rsync в `/opt/jav-kb/app` → `deploy/remote-install.sh`
(venv, зависимости, установка и запуск `jav-sync.timer`).
Прогресс — во вкладке **Actions** репозитория.

Если секреты ещё не заданы, деплой-шаги аккуратно пропускаются (CI при этом
всё равно гоняет тесты).

## Шаг 5. Первый запуск парсера (на сервере, один раз)

```bash
ssh -i deploy_key deploy@SERVER_IP
cd /opt/jav-kb/app
export JAV_DB_PATH=/opt/jav-kb/data/jav.db

# 1. Разведка: что доступно — REST API или только sitemap
/opt/jav-kb/venv/bin/python -m scraper probe

# 2а. Если API открыт (лучший случай): полный sync (~10-20 мин) + разбор
/opt/jav-kb/venv/bin/python -m scraper sync --full
/opt/jav-kb/venv/bin/python -m scraper parse

# 2б. Если API закрыт: fallback через sitemap + HTML (выкачка ~сутки)
/opt/jav-kb/venv/bin/python -m scraper discover
/opt/jav-kb/venv/bin/python -m scraper fetch          # можно прерывать/продолжать

# 3. Посмотреть, что получилось (в т.ч. реальные имена таксономий сайта)
/opt/jav-kb/venv/bin/python -m scraper stats
```

Важно: после первого `stats` посмотрите список таксономий. Если актрисы/студии
на сайте называются нестандартно, дополните словарь `KIND_HINTS` в
`scraper/parse.py` и перезапустите `parse` (пересчёт идёт из локального кэша,
без сети).

Для долгого fetch запускайте в `tmux`/`screen` или через
`systemd-run --user`, чтобы обрыв SSH не прервал выкачку.

## Шаг 6. Ежедневные обновления — уже настроены

CI устанавливает `jav-sync.timer`: каждый день в ~03:30 выполняется
`python -m scraper update` (инкрементальный sync по `modified_after` + parse).

Полезные команды на сервере (от пользователя `deploy`):

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
systemctl --user list-timers                  # когда следующий запуск
systemctl --user start jav-sync.service       # запустить sync вручную
journalctl --user -u jav-sync.service -f      # логи
```

## Просмотр базы знаний

Быстрый вариант — Datasette (веб-интерфейс с фасетами и поиском):

```bash
/opt/jav-kb/venv/bin/pip install datasette
/opt/jav-kb/venv/bin/datasette /opt/jav-kb/data/jav.db --host 127.0.0.1 --port 8001
# со своей машины: ssh -i deploy_key -L 8001:127.0.0.1:8001 deploy@SERVER_IP
# и открыть http://localhost:8001
```

(Наружу порт не открываем — доступ через SSH-туннель; при желании позже
поставим nginx + basic auth.)

## Переменные окружения парсера

| Переменная | По умолчанию | Что делает |
|---|---|---|
| `JAV_BASE_URL` | `https://jav.guru` | базовый URL (на случай смены зеркала) |
| `JAV_DB_PATH` | `data/jav.db` | путь к SQLite |
| `JAV_RATE_DELAY` | `1.0` | пауза между запросами, сек |
