import time

from curl_cffi import requests

from . import config

TRANSIENT_STATUSES = {429, 500, 502, 503, 520, 521, 522, 524}


class TransientHTTPError(Exception):
    pass


def make_session() -> requests.Session:
    # Имперсонация Chrome (TLS-отпечаток) — базовый способ пройти Cloudflare.
    return requests.Session(impersonate="chrome")


def get(session, url, *, params=None, tries=4, timeout=30):
    """GET с rate limit и экспоненциальным backoff на сетевых/5xx ошибках."""
    delay = 2.0
    for attempt in range(tries):
        time.sleep(config.RATE_DELAY)
        try:
            resp = session.get(url, params=params, timeout=timeout)
            if resp.status_code in TRANSIENT_STATUSES:
                raise TransientHTTPError(f"HTTP {resp.status_code} for {url}")
            return resp
        except Exception:
            if attempt == tries - 1:
                raise
            time.sleep(delay)
            delay *= 2
