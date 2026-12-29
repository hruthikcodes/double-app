"""Whether the server is healthy: the hourly job, backups, disk and memory. For the team.

`problems()` says in plain words what's wrong. The Overview page shows it, and the hourly job tells
admins, so a backup that stopped working doesn't go unnoticed until it's needed.
"""

import logging
import os
import shutil
from datetime import UTC, datetime, timedelta
from fnmatch import fnmatch
from pathlib import Path
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.config import get_settings
from app.models import JobRun, Notification
from app.schemas.insights import BackupOut, JobOut, SystemOut
from app.services import notifications

log = logging.getLogger("double.system")

HOURLY_JOB = "hourly"
STARTED_AT = datetime.now(UTC)  # when this process did
JOB_LATE_AFTER = timedelta(hours=2)
JOB_STUCK_AFTER = timedelta(minutes=30)  # it takes seconds
BACKUP_LATE_AFTER = timedelta(hours=26)  # it runs every night
KEEP_RUNS = timedelta(days=30)
DISK_LOW = 2 * 1024**3
PROBLEM_NOTICE = "system_problem"


# ---- the hourly job --------------------------------------------------------------------------


def job_started(db: Session, name: str = HOURLY_JOB) -> JobRun:
    db.execute(delete(JobRun).where(JobRun.created_at < clock.now() - KEEP_RUNS))
    run = JobRun(name=name, created_at=clock.now())
    db.add(run)
    db.commit()
    return run


def job_finished(
    db: Session, run: JobRun, result: dict[str, Any], error: Exception | None = None
) -> None:
    run.finished_at = clock.now()
    run.result = result
    run.error = f"{type(error).__name__}: {error}"[:500] if error else None
    db.commit()


def _error(run: JobRun) -> str | None:
    """A run that was killed halfway, say because memory ran out, couldn't record that itself."""
    if run.finished_at is None and clock.now() - run.created_at > JOB_STUCK_AFTER:
        return "It was stopped before it was done."
    return run.error


def _last_run(db: Session) -> JobRun | None:
    stmt = select(JobRun).where(JobRun.name == HOURLY_JOB).order_by(JobRun.created_at.desc())
    return db.scalar(stmt.limit(1))


# ---- the server ------------------------------------------------------------------------------


def _backup() -> BackupOut | None:
    """None when there's no backup folder we can read, as on a developer's computer."""
    try:
        with os.scandir(get_settings().backup_dir) as folder:
            files = [f.stat() for f in folder if fnmatch(f.name, "double-*.dump")]
    except OSError:
        return None
    last = max(files, key=lambda f: f.st_mtime, default=None)
    return BackupOut(
        last_at=datetime.fromtimestamp(last.st_mtime, UTC) if last else None,
        size_bytes=last.st_size if last else None,
        kept=len(files),
    )


def _memory() -> tuple[int | None, int | None]:
    """(available, total) in bytes."""
    try:
        lines = Path("/proc/meminfo").read_text().splitlines()
        kib = {name: int(rest.split()[0]) for name, _, rest in (li.partition(":") for li in lines)}
        return kib["MemAvailable"] * 1024, kib["MemTotal"] * 1024
    except (OSError, KeyError, ValueError, IndexError):
        return None, None


def _disk() -> tuple[int, int]:
    folder = get_settings().upload_dir
    usage = shutil.disk_usage(folder if folder.exists() else Path("/"))
    return usage.free, usage.total


def _hours(age: timedelta) -> str:
    hours = int(age.total_seconds() // 3600)
    return f"{hours} hours" if hours < 48 else f"{hours // 24} days"


def problems(db: Session, *, by_the_job: bool = False) -> list[str]:
    """`by_the_job`: the hourly job is asking, so it isn't late. What it finds must read the same
    an hour later, or `tell_admins` takes it for something new."""
    now = clock.now()
    found = []
    run = _last_run(db)
    if run is not None and not by_the_job:
        if now - run.created_at > JOB_LATE_AFTER:
            found.append(
                f"The hourly job hasn't run for {_hours(now - run.created_at)}. Bills aren't "
                "verified and offers don't expire until it does."
            )
        elif _error(run):
            found.append("The last hourly job didn't get done. The next one tries again.")
    if (backup := _backup()) is not None:
        if backup.last_at is None:
            found.append("There's no backup yet.")
        elif now - backup.last_at > BACKUP_LATE_AFTER:
            day = clock.to_ist(backup.last_at)
            found.append(f"The last backup is from {day.day} {day:%B %Y}.")
    if _disk()[0] < DISK_LOW:
        found.append("The server's disk is almost full.")
    return found


def tell_admins(db: Session) -> None:
    """Once a day for as long as it lasts. The caller commits."""
    for problem in problems(db, by_the_job=True):
        told = db.scalar(
            select(Notification.id)
            .where(
                Notification.type == PROBLEM_NOTICE,
                Notification.title == problem,
                Notification.created_at > clock.now() - timedelta(days=1),
            )
            .limit(1)
        )
        if told is None:
            log.warning(problem)
            notifications.notify_admins(db, PROBLEM_NOTICE, problem, "", "/admin/system")


def health(db: Session) -> SystemOut:
    run = _last_run(db)
    disk_free, disk_total = _disk()
    memory_free, memory_total = _memory()
    uploads = get_settings().upload_dir
    return SystemOut(
        problems=problems(db),
        running_since=STARTED_AT,
        job=JobOut(
            started_at=run.created_at if run else None,
            finished_at=run.finished_at if run else None,
            error=_error(run) if run else None,
            result=run.result if run else {},
        ),
        backup=_backup(),
        disk_free_bytes=disk_free,
        disk_total_bytes=disk_total,
        memory_free_bytes=memory_free,
        memory_total_bytes=memory_total,
        database_bytes=db.scalar(select(func.pg_database_size(func.current_database()))) or 0,
        uploads=sum(1 for f in uploads.rglob("*") if f.is_file()) if uploads.exists() else 0,
    )
