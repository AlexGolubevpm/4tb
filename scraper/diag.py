"""Диагностика доступа к сайту: что именно отвечает сервер на ключевые URL."""

import textwrap

from . import config, http

TARGETS = [
    ("Главная", "/"),
    ("WP REST API", "/wp-json/wp/v2/posts?per_page=1"),
    ("Sitemap (Yoast)", "/sitemap_index.xml"),
    ("Sitemap (WP core)", "/wp-sitemap.xml"),
    ("Sitemap (классический)", "/sitemap.xml"),
    ("robots.txt", "/robots.txt"),
]


def _snippet(resp, limit=280):
    text = resp.text[:5000]
    text = " ".join(text.split())
    return textwrap.shorten(text, width=limit, placeholder="…") or "(пустое тело)"


def diag():
    session = http.make_session()
    print(f"База: {config.BASE_URL}")
    print(f"Пауза между запросами: {config.RATE_DELAY}s\n")
    for name, path in TARGETS:
        url = config.BASE_URL + path
        try:
            resp = http.get(session, url, tries=1, timeout=25)
        except Exception as exc:
            print(f"[{name}] {url}\n  ОШИБКА СЕТИ: {exc}\n")
            continue
        ctype = resp.headers.get("content-type", "?")
        server = resp.headers.get("server", "?")
        print(f"[{name}] {url}")
        print(f"  HTTP {resp.status_code} | {ctype} | server: {server} | {len(resp.content)} байт")
        print(f"  Тело: {_snippet(resp)}\n")
    print("Готово. Если везде HTTP 403 и в теле упоминается Cloudflare / Just a moment —")
    print("сайт блокирует запросы с IP дата-центра, обсудим обход.")
