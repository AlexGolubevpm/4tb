"""Fallback-путь: выкачивание HTML-страниц из crawl_queue в raw_pages."""

import gzip

from . import http


def fetch_pending(conn, session, limit: int | None = None) -> int:
    q = "SELECT url FROM crawl_queue WHERE status = 'pending'"
    if limit:
        q += f" LIMIT {int(limit)}"
    urls = [r["url"] for r in conn.execute(q)]
    already = conn.execute(
        "SELECT count(*) c FROM crawl_queue WHERE status = 'done'"
    ).fetchone()["c"]
    total_all = already + len(urls)
    print(f"К выкачке: {len(urls)} URL (всего в очереди {total_all}, уже скачано {already})")
    done = errors = 0
    for i, url in enumerate(urls, 1):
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
            errors += 1
            conn.execute(
                "UPDATE crawl_queue SET status = 'error', last_error = ?, "
                "updated_at = datetime('now') WHERE url = ?",
                (str(exc), url),
            )
        if i % 20 == 0:
            conn.commit()
            pct = (already + i) * 100 // max(1, total_all)
            print(f"скачано {already + i}/{total_all} ({pct}%), ошибок за сессию: {errors}")
    conn.commit()
    print(f"Готово. Скачано за сессию: {done}, ошибок: {errors}")
    return done
