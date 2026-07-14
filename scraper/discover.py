"""Fallback-путь: список URL постов из sitemap, если REST API закрыт."""

import re

from . import config, http

SITEMAP_CANDIDATES = ["/sitemap_index.xml", "/wp-sitemap.xml", "/sitemap.xml"]
LOC_RE = re.compile(r"<loc>\s*([^<\s]+)\s*</loc>")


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
    page_urls = [u for u in locs if not u.endswith(".xml")]
    for sm in subsitemaps:
        sub = http.get(session, sm)
        page_urls.extend(LOC_RE.findall(sub.text))
        print(f"  {sm}: всего URL собрано {len(page_urls)}")
    added = 0
    for url in page_urls:
        cur = conn.execute(
            "INSERT OR IGNORE INTO crawl_queue (url, updated_at) "
            "VALUES (?, datetime('now'))",
            (url,),
        )
        added += cur.rowcount
    conn.commit()
    print(f"Новых URL в очереди: {added} (всего в sitemap: {len(page_urls)})")
    return added
