# Настройка сервера Hetzner — только через браузер

Сценарий: **своей машины нет**, есть GitHub в браузере и браузерная консоль
Hetzner. Поэтому CD сделан по pull-модели: сервер сам проверяет GitHub каждые
5 минут и, если появились новые коммиты, обновляет код и перезапускает таймеры.
Ничего копировать *из* консоли не нужно — только вставить в неё две строки.

Схема:

```
push в GitHub ──> GitHub Actions (CI: ruff + pytest)
                        │
                        ▼ (просто зелёная галочка)
сервер Hetzner ── jav-deploy.timer (каждые 5 мин): git fetch → reset → pip install
              └── jav-sync.timer   (ежедневно 03:30): scraper update (sync + parse)
```

## Шаг 1. Создать токен в GitHub (в браузере)

1. GitHub → аватар → **Settings** → внизу слева **Developer settings** →
   **Personal access tokens → Fine-grained tokens** → **Generate new token**.
2. Заполнить:
   - Token name: `hetzner-pull`
   - Expiration: 90 дней или больше
   - Repository access: **Only select repositories** → выбрать `4tb`
   - Permissions → Repository permissions → **Contents: Read-only**
3. **Generate token** и скопировать токен (показывается один раз).

Токен умеет только читать один этот репозиторий — даже утёкший, он не даёт
ни писать в код, ни трогать другие репозитории.

## Шаг 2. Открыть консоль сервера в Hetzner (в браузере)

1. [console.hetzner.cloud](https://console.hetzner.cloud) → ваш сервер →
   иконка консоли `>_` справа сверху.
2. Логин `root`. Если пароль root неизвестен — кнопка **Rescue → Reset root
   password** в панели сервера: новый пароль покажут/пришлют, входите с ним.

Вставка текста в браузерную консоль: обычно работает Ctrl+V или
правая кнопка мыши → Paste (в VNC-консоли есть кнопка вставки из буфера).

## Шаг 3. Вставить bootstrap-команду (одна вставка)

В консоли сервера (подставьте свой токен в первую строку):

```bash
GH_TOKEN="ВСТАВЬТЕ_СЮДА_ТОКЕН"
curl -fsSL -H "Authorization: Bearer $GH_TOKEN" -H "Accept: application/vnd.github.raw" \
  "https://api.github.com/repos/AlexGolubevpm/4tb/contents/deploy/setup-server.sh?ref=claude/web-scrape-metadata-kb-xzefdb" \
  | bash -s -- "$GH_TOKEN"
```

Скрипт (5–10 минут):
- обновляет систему, ставит python3/venv, git, sqlite3, ufw;
- создаёт непривилегированного пользователя `deploy` и `/opt/jav-kb/{app,data}`;
- клонирует репозиторий в `/opt/jav-kb/app` (токен сохраняется в remote-URL
  клона — так сервер сможет делать `git fetch` сам);
- ставит venv + зависимости;
- включает два systemd-таймера: `jav-deploy.timer` (авто-обновление кода
  каждые 5 минут) и `jav-sync.timer` (ежедневный запуск парсера в 03:30);
- включает firewall (открыт только SSH).

С этого момента CD работает: любой пуш в ветку подтянется на сервер в течение
5 минут (CI в GitHub Actions при этом гоняет линт и тесты — статус виден во
вкладке Actions).

## Шаг 4. Первый запуск парсера (в той же консоли, один раз)

Bootstrap ставит короткую команду `jav` (работает и от root — сама
переключается на пользователя deploy):

```bash
# 1. Разведка: что доступно — REST API или только sitemap
jav probe

# 2а. Если API открыт (лучший случай): полный sync (~10-20 мин) + разбор
jav sync --full
jav parse

# 2б. Если API закрыт: fallback через sitemap + HTML (выкачка ~сутки)
jav discover
jav fetch          # можно прерывать/продолжать

# 3. Итоги (в т.ч. реальные имена таксономий сайта)
jav stats
```

После первого `stats` посмотрите список таксономий. Если актрисы/студии на
сайте называются нестандартно, надо дополнить словарь `KIND_HINTS` в
`scraper/parse.py` (правится через GitHub в браузере — сервер сам подтянет)
и перезапустить `parse` — пересчёт идёт из локального кэша, без сети.

Долгие операции (полный `fetch`) лучше запускать так, чтобы закрытая вкладка
их не убила:

```bash
systemd-run --user --unit=jav-first-fetch \
    --setenv=JAV_DB_PATH=/opt/jav-kb/data/jav.db \
    --working-directory=/opt/jav-kb/app \
    /opt/jav-kb/venv/bin/python -m scraper fetch
journalctl --user -u jav-first-fetch -f    # смотреть прогресс
```

## Обслуживание

Всё — из браузерной консоли, от пользователя `deploy`
(`sudo -u deploy -i`, затем `export XDG_RUNTIME_DIR=/run/user/$(id -u)`):

```bash
systemctl --user list-timers                  # расписание деплоя и sync
systemctl --user start jav-deploy.service     # форсировать деплой сейчас
systemctl --user start jav-sync.service       # форсировать sync сейчас
journalctl --user -u jav-deploy.service -n 20 # лог последних деплоев
journalctl --user -u jav-sync.service -f      # лог парсера
```

Когда истечёт срок токена: сгенерировать новый (шаг 1) и в консоли выполнить

```bash
sudo -u deploy git -C /opt/jav-kb/app remote set-url origin \
  "https://x-access-token:НОВЫЙ_ТОКЕН@github.com/AlexGolubevpm/4tb.git"
```

## Веб-панель управления

На сервере работает панель (`jav-ui.service`, порт 8080): запуск и остановка
парсинга, живой лог, история задач с перезапуском, таблицы DVD / актрис /
студий / лейблов / тегов, ошибки. Главный ключ базы — DVD-код: карточка DVD
объединяет все версии поста и все связанные сущности.

- Адрес: `http://IP_СЕРВЕРА:8080`
- Логин: `jav`, пароль: `cat /opt/jav-kb/data/ui-password` (печатается и в
  конце bootstrap-скрипта)
- Порт 8080 открывается в ufw скриптом установки. Если сервер настраивался
  старой версией скрипта — один раз выполнить от root: `ufw allow 8080`

Трафик идёт по HTTP (без TLS): пароль защищает от посторонних, но на публичном
Wi-Fi лучше не входить. TLS через nginx + certbot можно добавить позже.

## Переменные окружения парсера

| Переменная | По умолчанию | Что делает |
|---|---|---|
| `JAV_BASE_URL` | `https://jav.guru` | базовый URL (на случай смены зеркала) |
| `JAV_DB_PATH` | `data/jav.db` | путь к SQLite |
| `JAV_RATE_DELAY` | `1.0` | пауза между запросами, сек |
