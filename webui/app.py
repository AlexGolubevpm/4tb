"""Веб-панель управления парсером: FastAPI + одностраничный интерфейс."""

import secrets
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from scraper import config, db

from . import jobs

app = FastAPI(title="JAV KB", docs_url=None, redoc_url=None)
security = HTTPBasic()

STATIC = Path(__file__).resolve().parent / "static"


def _load_password() -> str:
    import os

    if os.environ.get("JAV_UI_PASSWORD"):
        return os.environ["JAV_UI_PASSWORD"]
    pfile = Path(config.DB_PATH).resolve().parent / "ui-password"
    pfile.parent.mkdir(parents=True, exist_ok=True)
    if not pfile.exists():
        alphabet = "abcdefghjkmnpqrstuvwxyz23456789"  # без похожих символов
        pfile.write_text("".join(secrets.choice(alphabet) for _ in range(10)) + "\n")
        pfile.chmod(0o600)
    return pfile.read_text().strip()


PASSWORD = _load_password()


def auth(creds: HTTPBasicCredentials = Depends(security)):
    if not secrets.compare_digest(creds.password.encode(), PASSWORD.encode()):
        raise HTTPException(401, "bad password", headers={"WWW-Authenticate": "Basic"})
    return True


@app.get("/", include_in_schema=False)
def index(_=Depends(auth)):
    return FileResponse(STATIC / "index.html")


@app.get("/api/overview")
def overview(_=Depends(auth)):
    conn = db.connect()
    try:
        c = {}
        c["dvds"] = conn.execute(
            "SELECT count(DISTINCT dvd_code) n FROM movies WHERE dvd_code IS NOT NULL"
        ).fetchone()["n"]
        c["posts"] = conn.execute("SELECT count(*) n FROM movies").fetchone()["n"]
        c["wp_posts"] = conn.execute("SELECT count(*) n FROM wp_posts").fetchone()["n"]
        c["raw_pages"] = conn.execute("SELECT count(*) n FROM raw_pages").fetchone()["n"]
        c["parse_errors"] = conn.execute("SELECT count(*) n FROM parse_errors").fetchone()["n"]
        for r in conn.execute("SELECT kind, count(*) n FROM entities GROUP BY kind"):
            c[r["kind"]] = r["n"]
        queue = {"pending": 0, "done": 0, "error": 0}
        for r in conn.execute("SELECT status, count(*) n FROM crawl_queue GROUP BY status"):
            queue[r["status"]] = r["n"]
        job = jobs.current(conn)
        last = conn.execute(
            "SELECT * FROM jobs WHERE status != 'running' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return {
            "counts": c,
            "queue": queue,
            "job": job,
            "last_job": dict(last) if last else None,
            "last_sync": db.get_meta(conn, "last_modified"),
            "base_url": config.BASE_URL,
        }
    finally:
        conn.close()


@app.post("/api/jobs/{command}")
def start_job(command: str, _=Depends(auth)):
    conn = db.connect()
    try:
        job_id = jobs.start(conn, command)
        return {"id": job_id}
    except KeyError:
        raise HTTPException(400, f"unknown command: {command}")
    except RuntimeError:
        raise HTTPException(409, "job already running")
    finally:
        conn.close()


@app.post("/api/jobs/current/stop")
def stop_job(_=Depends(auth)):
    conn = db.connect()
    try:
        return {"stopped": jobs.stop(conn)}
    finally:
        conn.close()


@app.get("/api/jobs")
def job_history(limit: int = Query(15, le=100), _=Depends(auth)):
    conn = db.connect()
    try:
        jobs.reconcile(conn)
        rows = conn.execute(
            "SELECT id, command, status, exit_code, started_at, finished_at "
            "FROM jobs ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@app.get("/api/jobs/{job_id}/log")
def job_log(job_id: int, offset: int = 0, _=Depends(auth)):
    conn = db.connect()
    try:
        jobs.reconcile(conn)
        row = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if not row:
            raise HTTPException(404)
        out = jobs.read_log(row, offset)
        out["status"] = row["status"]
        return out
    finally:
        conn.close()


@app.get("/api/dvds")
def dvds(
    q: str = "",
    page: int = Query(1, ge=1),
    per: int = Query(50, le=200),
    entity: int | None = None,
    _=Depends(auth),
):
    conn = db.connect()
    try:
        where, params = ["m.dvd_code IS NOT NULL"], []
        if q:
            where.append("(m.dvd_code LIKE ? OR m.title LIKE ?)")
            params += [f"%{q}%", f"%{q}%"]
        if entity:
            where.append(
                "m.id IN (SELECT movie_id FROM movie_entities WHERE entity_id = ?)"
            )
            params.append(entity)
        w = " AND ".join(where)
        total = conn.execute(
            f"SELECT count(DISTINCT m.dvd_code) n FROM movies m WHERE {w}", params
        ).fetchone()["n"]
        rows = conn.execute(
            f"""SELECT m.dvd_code, min(m.title) title,
                       max(m.release_date) release_date, count(*) versions,
                       min(m.poster_url) poster_url, min(m.source_url) source_url
                FROM movies m WHERE {w}
                GROUP BY m.dvd_code
                ORDER BY (max(m.release_date) IS NULL), max(m.release_date) DESC
                LIMIT ? OFFSET ?""",
            params + [per, (page - 1) * per],
        ).fetchall()
        items = [dict(r) for r in rows]
        codes = [r["dvd_code"] for r in items]
        ent_map = {}
        if codes:
            marks = ",".join("?" * len(codes))
            for r in conn.execute(
                f"""SELECT m.dvd_code, e.id, e.kind, e.name
                    FROM movies m
                    JOIN movie_entities me ON me.movie_id = m.id
                    JOIN entities e ON e.id = me.entity_id
                    WHERE m.dvd_code IN ({marks})""",
                codes,
            ):
                ent_map.setdefault(r["dvd_code"], {}).setdefault(r["kind"], [])
                bucket = ent_map[r["dvd_code"]][r["kind"]]
                if not any(x["id"] == r["id"] for x in bucket):
                    bucket.append({"id": r["id"], "name": r["name"]})
        for it in items:
            it["entities"] = ent_map.get(it["dvd_code"], {})
        return {"total": total, "page": page, "per": per, "items": items}
    finally:
        conn.close()


@app.get("/api/dvds/{code}")
def dvd_detail(code: str, _=Depends(auth)):
    conn = db.connect()
    try:
        versions = conn.execute(
            "SELECT * FROM movies WHERE dvd_code = ? ORDER BY id", (code,)
        ).fetchall()
        if not versions:
            raise HTTPException(404)
        ents = conn.execute(
            """SELECT DISTINCT e.id, e.kind, e.name, e.source_url
               FROM movies m
               JOIN movie_entities me ON me.movie_id = m.id
               JOIN entities e ON e.id = me.entity_id
               WHERE m.dvd_code = ? ORDER BY e.kind, e.name""",
            (code,),
        ).fetchall()
        grouped = {}
        for e in ents:
            grouped.setdefault(e["kind"], []).append(
                {"id": e["id"], "name": e["name"], "source_url": e["source_url"]}
            )
        return {
            "dvd_code": code,
            "versions": [dict(v) for v in versions],
            "entities": grouped,
        }
    finally:
        conn.close()


@app.get("/api/entities")
def entities(
    kind: str = "actress",
    q: str = "",
    page: int = Query(1, ge=1),
    per: int = Query(50, le=200),
    _=Depends(auth),
):
    conn = db.connect()
    try:
        params = [kind]
        w = "e.kind = ?"
        if q:
            w += " AND e.name LIKE ?"
            params.append(f"%{q}%")
        total = conn.execute(
            f"SELECT count(*) n FROM entities e WHERE {w}", params
        ).fetchone()["n"]
        rows = conn.execute(
            f"""SELECT e.id, e.name, e.source_url,
                       count(DISTINCT m.dvd_code) films
                FROM entities e
                LEFT JOIN movie_entities me ON me.entity_id = e.id
                LEFT JOIN movies m ON m.id = me.movie_id
                WHERE {w}
                GROUP BY e.id ORDER BY films DESC, e.name
                LIMIT ? OFFSET ?""",
            params + [per, (page - 1) * per],
        ).fetchall()
        return {
            "total": total,
            "page": page,
            "per": per,
            "items": [dict(r) for r in rows],
        }
    finally:
        conn.close()


@app.get("/api/errors")
def errors(_=Depends(auth)):
    conn = db.connect()
    try:
        parse_errs = conn.execute(
            "SELECT source, reason, created_at FROM parse_errors "
            "ORDER BY created_at DESC LIMIT 200"
        ).fetchall()
        crawl_errs = conn.execute(
            "SELECT url, last_error, updated_at FROM crawl_queue "
            "WHERE status = 'error' ORDER BY updated_at DESC LIMIT 200"
        ).fetchall()
        return {
            "parse": [dict(r) for r in parse_errs],
            "crawl": [dict(r) for r in crawl_errs],
        }
    finally:
        conn.close()


@app.exception_handler(Exception)
async def on_error(request, exc):
    if isinstance(exc, HTTPException):
        raise exc
    return JSONResponse({"detail": str(exc)}, status_code=500)
