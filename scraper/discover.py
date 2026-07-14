"""Fallback-путь: список URL постов из sitemap, если REST API закрыт."""

import re

from . import config, http

SITEMAP_CANDIDATES = ["/sitemap_index.xml", "/wp-sitemap.xml", "/sitemap.xml"]
LOC_RE = re.compile(r"<loc>\s*([^<\s]+)\s*</loc>")
# Страницы фильмов на jav.guru имеют вид /{числовой id}/{slug}/ —
# страницы тегов/актрис/категорий в очередь не берём.
MOVIE_URL_RE = re.compile(re.escape(config.BASE_URL) + r"/\d{2,}/")


def find_sitemap(session) -> str | None:
    for path in SITEMAP_CANDIDATES:
        url = config.BASE_URL + path
        try:
            resp = http.get(session, url, tries=2)
        except Exception:
            continue
        if resp.status_code == 200 and "<loc>" in resp.text:
            return url
    return None


def _enqueue(conn, urls) -> tuple[int, int]:
    added = skipped = 0
    for url in urls:
        if not MOVIE_URL_RE.match(url):
            skipped += 1
            continue
        cur = conn.execute(
            "INSERT OR IGNORE INTO crawl_queue (url, updated_at) "
            "VALUES (?, datetime('now'))",
            (url,),
        )
        added += cur.rowcount
    conn.commit()
    return added, skipped


def discover(conn, session) -> int:
    root = find_sitemap(session)
    if not root:
        print("Sitemap не найден ни по одному из стандартных путей.")
        return 0
    print(f"Sitemap: {root}")
    resp = http.get(session, root)
    locs = LOC_RE.findall(resp.text)
    # Если это sitemap index — обойти вложенные (посты обычно в *post*.xml).
    subsitemaps = [u for u in locs if u.endswith(".xml")]
    total_added = total_skipped = 0
    a, s = _enqueue(conn, [u for u in locs if not u.endswith(".xml")])
    total_added, total_skipped = total_added + a, total_skipped + s
    for i, sm in enumerate(subsitemaps, 1):
        sub = http.get(session, sm)
        a, s = _enqueue(conn, LOC_RE.findall(sub.text))
        total_added, total_skipped = total_added + a, total_skipped + s
        print(
            f"[{i}/{len(subsitemaps)}] {sm.rsplit('/', 1)[-1]}: "
            f"+{a} в очередь (пропущено не-фильмов: {s})"
        )
    print(f"Итого новых URL фильмов в очереди: {total_added}, пропущено: {total_skipped}")
    return total_added
