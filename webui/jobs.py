"""Запуск команд парсера как подпроцессов с логами и состоянием в SQLite.

Одновременно выполняется не больше одной задачи (SQLite — один писатель).
Состояние хранится в таблице jobs, так что история и «застрявшие» задачи
корректно переживают перезапуск веб-сервера.
"""

import os
import signal
import subprocess
import sys
from pathlib import Path

from scraper import config

COMMANDS = {
    "probe": ["probe"],
    "diag": ["diag"],
    "sync": ["sync"],
    "sync_full": ["sync", "--full"],
    "parse": ["parse"],
    "update": ["update"],
    "update_full": ["update", "--full"],
    "discover": ["discover"],
    "fetch": ["fetch"],
}

_proc: subprocess.Popen | None = None
_job_id: int | None = None


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def log_dir() -> Path:
    d = Path(config.DB_PATH).resolve().parent / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _pid_alive(pid) -> bool:
    if not pid:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def reconcile(conn):
    """Фиксирует завершение своего процесса и «осиротевшие» running-задачи."""
    global _proc, _job_id
    if _proc is not None and _proc.poll() is not None:
        status = "done" if _proc.returncode == 0 else "error"
        conn.execute(
            "UPDATE jobs SET status=?, exit_code=?, finished_at=datetime('now') "
            "WHERE id=? AND status='running'",
            (status, _proc.returncode, _job_id),
        )
        conn.commit()
        _proc, _job_id = None, None
    for row in conn.execute("SELECT id, pid FROM jobs WHERE status='running'").fetchall():
        if row["id"] == _job_id:
            continue
        if not _pid_alive(row["pid"]):
            conn.execute(
                "UPDATE jobs SET status='aborted', finished_at=datetime('now') WHERE id=?",
                (row["id"],),
            )
    conn.commit()


def current(conn):
    reconcile(conn)
    row = conn.execute(
        "SELECT * FROM jobs WHERE status='running' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return dict(row) if row else None


def start(conn, command: str) -> int:
    global _proc, _job_id
    if command not in COMMANDS:
        raise KeyError(command)
    if current(conn):
        raise RuntimeError("busy")
    cur = conn.execute(
        "INSERT INTO jobs (command, status) VALUES (?, 'running') RETURNING id",
        (command,),
    )
    job_id = cur.fetchone()["id"]
    log_path = log_dir() / f"job-{job_id}.log"
    with open(log_path, "ab") as logf:
        proc = subprocess.Popen(
            [sys.executable, "-u", "-m", "scraper", *COMMANDS[command]],
            stdout=logf,
            stderr=subprocess.STDOUT,
            cwd=repo_root(),
            start_new_session=True,  # своя process group — для аккуратного kill
        )
    conn.execute(
        "UPDATE jobs SET pid=?, log_path=? WHERE id=?",
        (proc.pid, str(log_path), job_id),
    )
    conn.commit()
    _proc, _job_id = proc, job_id
    return job_id


def stop(conn) -> bool:
    global _proc, _job_id
    row = conn.execute(
        "SELECT id, pid FROM jobs WHERE status='running' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if not row:
        return False
    try:
        os.killpg(row["pid"], signal.SIGTERM)
    except (OSError, ProcessLookupError):
        pass
    if _job_id == row["id"] and _proc is not None:
        try:
            _proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(row["pid"], signal.SIGKILL)
            except (OSError, ProcessLookupError):
                pass
        _proc, _job_id = None, None
    conn.execute(
        "UPDATE jobs SET status='killed', finished_at=datetime('now') WHERE id=?",
        (row["id"],),
    )
    conn.commit()
    return True


def read_log(row, offset: int = 0, limit: int = 262144):
    path = row["log_path"]
    if not path or not Path(path).exists():
        return {"offset": offset, "text": ""}
    with open(path, "rb") as f:
        f.seek(offset)
        data = f.read(limit)
    return {"offset": offset + len(data), "text": data.decode("utf-8", errors="replace")}
