"""Основной путь сбора: WordPress REST API (/wp-json/wp/v2)."""

import json

from . import config, db, http

API = f"{config.BASE_URL}/wp-json/wp/v2"


def fetch_paginated(session, endpoint, params=None):
    """Итерирует все элементы эндпоинта постранично (per_page=100)."""
    page = 1
    while True:
        q = {"per_page": 100, "page": page, **(params or {})}
        resp = http.get(session, f"{API}/{endpoint}", params=q)
        if resp.status_code == 400:  # rest_post_invalid_page_number — конец
            return
        resp.raise_for_status()
        items = resp.json()
        if not items:
            return
        yield from items
        total = resp.headers.get("X-WP-TotalPages", "?")
        print(f"  {endpoint}: страница {page}/{total}")
        page += 1


def probe(session) -> bool:
    """Проверяет, открыт ли REST API."""
    resp = http.get(session, f"{API}/posts", params={"per_page": 1})
    ok = resp.status_code == 200 and resp.headers.get("content-type", "").startswith(
        "application/json"
    )
    total = resp.headers.get("X-WP-Total", "?")
    print(f"wp-json: HTTP {resp.status_code}, всего постов: {total if ok else 'n/a'}")
    return ok


def sync_taxonomies(conn, session):
    """Забирает список таксономий и все их термины в wp_taxonomies / wp_terms."""
    resp = http.get(session, f"{API.rsplit('/wp/v2', 1)[0]}/wp/v2/taxonomies")
    resp.raise_for_status()
    taxonomies = resp.json()
    for slug, tax in taxonomies.items():
        rest_base = tax.get("rest_base") or slug
        conn.execute(
            "INSERT OR REPLACE INTO wp_taxonomies (rest_base, slug, name, json) "
            "VALUES (?, ?, ?, ?)",
            (rest_base, slug, tax.get("name"), json.dumps(tax, ensure_ascii=False)),
        )
        print(f"Таксономия: {slug} (rest_base={rest_base})")
        for term in fetch_paginated(session, rest_base):
            conn.execute(
                "INSERT OR REPLACE INTO wp_terms (taxonomy, term_id, name, link, json) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    rest_base,
                    term["id"],
                    term.get("name"),
                    term.get("link"),
                    json.dumps(term, ensure_ascii=False),
                ),
            )
        conn.commit()


def sync_posts(conn, session, full=False):
    """Забирает посты. По умолчанию — инкрементально с последнего sync."""
    params = {"orderby": "modified", "order": "desc"}
    last = None if full else db.get_meta(conn, "last_modified")
    if last:
        params["modified_after"] = last
        print(f"Инкрементальный sync: modified_after={last}")
    count, max_modified = 0, last or ""
    for post in fetch_paginated(session, "posts", params):
        conn.execute(
            "INSERT OR REPLACE INTO wp_posts (id, modified, json) VALUES (?, ?, ?)",
            (post["id"], post.get("modified"), json.dumps(post, ensure_ascii=False)),
        )
        max_modified = max(max_modified, post.get("modified") or "")
        count += 1
        if count % 500 == 0:
            conn.commit()
    conn.commit()
    if max_modified:
        db.set_meta(conn, "last_modified", max_modified)
    print(f"Постов получено/обновлено: {count}")
    return count
