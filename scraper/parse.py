"""Разбор сырых данных (wp_posts JSON) в нормализованные таблицы."""

import json
import re

from . import normalize

# Классификация таксономий по их rest_base/slug. Дополняется после разведки:
# `python -m scraper stats` покажет фактические имена таксономий сайта.
KIND_HINTS = {
    "actress": ("actress", "actresses", "star", "cast", "idol", "pornstar"),
    "studio": ("studio", "studios", "maker", "makers"),
    "label": ("label", "labels"),
    "director": ("director", "directors"),
    "category": ("categories", "category"),
    "tag": ("tags", "tag", "genre", "genres"),
}

IMG_RE = re.compile(r'<img[^>]+src=["\']([^"\']+)["\']', re.I)


def classify_taxonomy(rest_base: str) -> str:
    base = rest_base.lower()
    for kind, hints in KIND_HINTS.items():
        if any(h in base for h in hints):
            return kind
    return "tag"


def movie_from_wp_post(post: dict) -> dict:
    """Чистая функция: WP-пост (dict) -> поля для таблицы movies."""
    title = normalize.clean_text((post.get("title") or {}).get("rendered"))
    content = (post.get("content") or {}).get("rendered") or ""
    img = IMG_RE.search(content)
    excerpt = normalize.clean_text(
        re.sub(r"<[^>]+>", " ", (post.get("excerpt") or {}).get("rendered") or "")
    )
    return {
        "source_post_id": post["id"],
        "dvd_code": normalize.extract_dvd_code(title),
        "title": title,
        "release_date": (post.get("date") or "")[:10] or None,
        "description": excerpt,
        "poster_url": img.group(1) if img else None,
        "source_url": post.get("link"),
    }


def term_ids_by_taxonomy(post: dict, known_rest_bases: set[str]) -> dict[str, list]:
    """Ключи поста, совпадающие с rest_base таксономий -> списки term id."""
    out = {}
    for key, value in post.items():
        if key in known_rest_bases and isinstance(value, list) and value:
            out[key] = value
    return out


def parse_wp_posts(conn) -> int:
    """Прогоняет все wp_posts через разбор, наполняет movies/entities/movie_entities."""
    rest_bases = {
        r["rest_base"]: classify_taxonomy(r["rest_base"])
        for r in conn.execute("SELECT rest_base FROM wp_taxonomies")
    }
    terms = {
        (r["taxonomy"], r["term_id"]): (r["name"], r["link"])
        for r in conn.execute("SELECT taxonomy, term_id, name, link FROM wp_terms")
    }
    count = 0
    for row in conn.execute("SELECT json FROM wp_posts"):
        post = json.loads(row["json"])
        movie = movie_from_wp_post(post)
        if not movie["title"]:
            conn.execute(
                "INSERT INTO parse_errors (source, reason) VALUES (?, ?)",
                (str(post.get("id")), "no title"),
            )
            continue
        cur = conn.execute(
            """INSERT INTO movies (source_post_id, dvd_code, title, release_date,
                                   description, poster_url, source_url)
               VALUES (:source_post_id, :dvd_code, :title, :release_date,
                       :description, :poster_url, :source_url)
               ON CONFLICT (source_post_id) DO UPDATE SET
                   dvd_code=excluded.dvd_code, title=excluded.title,
                   release_date=excluded.release_date, description=excluded.description,
                   poster_url=excluded.poster_url, source_url=excluded.source_url,
                   parsed_at=datetime('now')
               RETURNING id""",
            movie,
        )
        movie_id = cur.fetchone()["id"]
        conn.execute("DELETE FROM movie_entities WHERE movie_id = ?", (movie_id,))
        for rest_base, ids in term_ids_by_taxonomy(post, set(rest_bases)).items():
            kind = rest_bases[rest_base]
            for term_id in ids:
                name, link = terms.get((rest_base, term_id), (None, None))
                if not name:
                    continue
                ecur = conn.execute(
                    "INSERT INTO entities (kind, name, source_url) VALUES (?, ?, ?) "
                    "ON CONFLICT (kind, name) DO UPDATE SET source_url=excluded.source_url "
                    "RETURNING id",
                    (kind, normalize.clean_text(name), link),
                )
                conn.execute(
                    "INSERT OR IGNORE INTO movie_entities (movie_id, entity_id) "
                    "VALUES (?, ?)",
                    (movie_id, ecur.fetchone()["id"]),
                )
        count += 1
        if count % 1000 == 0:
            conn.commit()
            print(f"  разобрано: {count}")
    conn.commit()
    return count
