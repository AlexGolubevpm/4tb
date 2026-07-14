"""Fallback-путь: выкачивание HTML-страниц из crawl_queue в raw_pages."""

import gzip

from . import http


def fetch_pending(conn, session, limit: int | None = None) -> int:
    q = "SELECT url FROM crawl_queue WHERE status = 'pending'"
    if limit:
        q += f" LIMIT {int(limit)}"
    urls = [r["url"] for r in conn.execute(q)]
    print(f"К выкачке: {len(urls)} URL")
    done = 0
    for url in urls:
        try:
            resp = http.get(session, url)
            conn.execute(
                "INSERT OR REPLACE INTO raw_pages (url, html, http_status) "
                "VALUES (?, ?, ?)",
                (url, gzip.compress(resp.content), resp.status_code),
            )
            conn.execute(
                "UPDATE crawl_queue SET status = 'done', updated_at = datetime('now') "
                "WHERE url = ?",
                (url,),
            )
            done += 1
        except Exception as exc:
            conn.execute(
                "UPDATE crawl_queue SET status = 'error', last_error = ?, "
                "updated_at = datetime('now') WHERE url = ?",
                (str(exc), url),
            )
        if done % 100 == 0:
            conn.commit()
            print(f"  скачано: {done}/{len(urls)}")
    conn.commit()
    print(f"Скачано: {done}, ошибок: {len(urls) - done}")
    return done
