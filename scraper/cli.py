import argparse
import sys

from . import config, db, diag, discover, fetch, http, parse, wp


def cmd_probe(_args):
    """Разведка: что доступно — REST API, sitemap."""
    session = http.make_session()
    print(f"База: {config.BASE_URL}")
    try:
        api_ok = wp.probe(session)
    except Exception as exc:
        print(f"wp-json: недоступен ({exc})")
        api_ok = False
    sitemap = discover.find_sitemap(session)
    print(f"sitemap: {sitemap or 'не найден'}")
    if api_ok:
        print("=> используем REST API: `sync --full`, затем `parse`")
    elif sitemap:
        print("=> REST API закрыт, используем sitemap: `discover`, `fetch`, `parse`")
    else:
        print("=> ни API, ни sitemap: нужен обход пагинации (см. PLAN.md)")


def cmd_sync(args):
    conn = db.connect()
    session = http.make_session()
    wp.sync_taxonomies(conn, session)
    wp.sync_posts(conn, session, full=args.full)


def cmd_parse(_args):
    conn = db.connect()
    n_api = parse.parse_wp_posts(conn)
    n_html = parse.parse_raw_pages(conn)
    print(f"Разобрано: из API {n_api}, из HTML {n_html}")


def cmd_update(args):
    """Инкрементальный цикл для cron/systemd: sync + parse."""
    conn = db.connect()
    session = http.make_session()
    wp.sync_taxonomies(conn, session)
    if wp.sync_posts(conn, session, full=args.full):
        parse.parse_wp_posts(conn)
    parse.parse_raw_pages(conn)


def cmd_diag(_args):
    diag.diag()


def cmd_discover(_args):
    discover.discover(db.connect(), http.make_session())


def cmd_fetch(args):
    fetch.fetch_pending(db.connect(), http.make_session(), limit=args.limit)


def cmd_stats(_args):
    conn = db.connect()
    for table in ("wp_posts", "wp_terms", "movies", "entities",
                  "movie_entities", "crawl_queue", "raw_pages", "parse_errors"):
        n = conn.execute(f"SELECT count(*) c FROM {table}").fetchone()["c"]
        print(f"{table:16} {n}")
    print("\nТаксономии сайта:")
    for r in conn.execute("SELECT rest_base, name FROM wp_taxonomies"):
        kind = parse.classify_taxonomy(r["rest_base"])
        print(f"  {r['rest_base']:20} -> {kind:10} ({r['name']})")
    print("\nСущности по типам:")
    for r in conn.execute("SELECT kind, count(*) c FROM entities GROUP BY kind"):
        print(f"  {r['kind']:10} {r['c']}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="scraper", description="jav.guru metadata KB")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("probe", help="проверить доступность wp-json и sitemap")
    sub.add_parser("diag", help="диагностика: коды ответов сайта по ключевым URL")
    sp = sub.add_parser("sync", help="забрать посты и таксономии через WP REST API")
    sp.add_argument("--full", action="store_true", help="полный, а не инкрементальный")
    sub.add_parser("parse", help="wp_posts -> movies/entities")
    sp = sub.add_parser("update", help="sync + parse (для cron)")
    sp.add_argument("--full", action="store_true")
    sub.add_parser("discover", help="fallback: sitemap -> crawl_queue")
    sp = sub.add_parser("fetch", help="fallback: скачать HTML из очереди")
    sp.add_argument("--limit", type=int, default=None)
    sub.add_parser("stats", help="статистика базы")

    args = p.parse_args(argv)
    handler = {
        "probe": cmd_probe, "sync": cmd_sync, "parse": cmd_parse,
        "update": cmd_update, "discover": cmd_discover, "fetch": cmd_fetch,
        "stats": cmd_stats, "diag": cmd_diag,
    }[args.cmd]
    handler(args)


if __name__ == "__main__":
    sys.exit(main())
