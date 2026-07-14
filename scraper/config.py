import os

BASE_URL = os.environ.get("JAV_BASE_URL", "https://jav.guru").rstrip("/")
DB_PATH = os.environ.get("JAV_DB_PATH", "data/jav.db")
# Пауза между HTTP-запросами, секунды. Не опускать ниже 0.5 — уважаем сайт.
RATE_DELAY = float(os.environ.get("JAV_RATE_DELAY", "1.0"))
