
import json
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

JOBS_FILE = Path("jobs.json")
HISTORY_FILE = Path("jobs_history.json")
TAIPEI = ZoneInfo("Asia/Taipei")


def now_taipei():
    return datetime.now(TAIPEI)


def parse_date(value):
    if not value:
        return None

    try:
        result = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

        if result.tzinfo is None:
            return None

        return result.astimezone(TAIPEI)

    except (ValueError, TypeError):
        return None


def job_key(job):
    return (
        str(job.get("id") or "").strip()
        or str(job.get("url") or "").strip()
        or str(job.get("title") or "").strip().lower()
    )


def load_json(path, default):
    if not path.exists():
        return default

    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as error:
        raise RuntimeError(
            f"Cannot safely read {path}: {error}"
        )


def save_json(path, data):
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )


def main():
    jobs = load_json(JOBS_FILE, [])
    history = load_json(HISTORY_FILE, [])

    if not isinstance(jobs, list):
        raise RuntimeError("jobs.json must contain a list")

    if not isinstance(history, list):
        raise RuntimeError("jobs_history.json must contain a list")

    current_time = now_taipei()

    history_by_key = {
        job_key(job): job
        for job in history
        if job_key(job)
    }

    active_jobs = []
    seen = set()

    for job in jobs:
        if not isinstance(job, dict):
            continue

        key = job_key(job)

        if not key or key in seen:
            continue

        seen.add(key)

        previous = history_by_key.get(key)

        # 已下架任務只有在官方確認重新開放時才能恢復
        if previous:
            reopened = (
                job.get("official_status") == "open"
                and job.get("official_status_verified") is True
                and job.get("reopened_verified") is True
            )

            if not reopened:
                continue

            history_by_key.pop(key, None)

        # 官方確認關閉或撤回，才下架
        officially_closed = (
            job.get("official_status") in ("closed", "withdrawn")
            and job.get("official_status_verified") is True
        )

        deadline = parse_date(job.get("expires_at"))

        officially_expired = (
            deadline is not None
            and job.get("deadline_verified") is True
            and deadline <= current_time
        )

        if officially_closed or officially_expired:
            job["status"] = "closed"
            job["closed_at"] = current_time.isoformat()
            history_by_key[key] = job
            continue

        # 沒有官方確認，或來源暫時無法查核，一律保留
        if job.get("source_check_failed") is True:
            job["status"] = "pending_verification"
            job["countdown"] = "待確認"

        elif job.get("official_status_verified") is not True:
            job["status"] = "pending_verification"
            job["countdown"] = "待確認"

        elif deadline is None or job.get("deadline_verified") is not True:
            job["status"] = "open"
            job["countdown"] = "未公布截止日期"

        else:
            remaining = deadline - current_time
            total_seconds = int(remaining.total_seconds())
            days = max(0, (total_seconds + 86399) // 86400)

            job["status"] = "open"
            job["countdown"] = f"剩餘 {days} 天"

        job["last_checked_at"] = current_time.isoformat()
        active_jobs.append(job)

    save_json(JOBS_FILE, active_jobs)
    save_json(HISTORY_FILE, list(history_by_key.values()))

    print(f"Active jobs: {len(active_jobs)}")
    print(f"Archived jobs: {len(history_by_key)}")
    print("Daily maintenance completed.")


if __name__ == "__main__":
    main()
