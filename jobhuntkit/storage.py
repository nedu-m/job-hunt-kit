import json
import sqlite3
from pathlib import Path


SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    url TEXT NOT NULL UNIQUE,
    source TEXT,
    platform TEXT,
    company TEXT,
    company_slug TEXT,
    title TEXT,
    location TEXT,
    remote INTEGER DEFAULT 0,
    department TEXT,
    employment_type TEXT,
    description TEXT,
    snippet TEXT,
    query TEXT,
    eligibility_score INTEGER DEFAULT 50,
    eligibility_band TEXT DEFAULT 'medium',
    geo_blocked INTEGER DEFAULT 0,
    signal_reason TEXT DEFAULT '',
    positive_signals TEXT DEFAULT '',
    negative_signals TEXT DEFAULT '',
    fit_score INTEGER,
    apply_priority TEXT,
    seniority_match TEXT,
    stack_match TEXT DEFAULT '[]',
    stack_gaps TEXT DEFAULT '[]',
    red_flags TEXT DEFAULT '[]',
    one_line TEXT,
    status TEXT DEFAULT 'new',
    notes TEXT DEFAULT '',
    first_seen TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT,
    results_count INTEGER DEFAULT 0,
    new_count INTEGER DEFAULT 0,
    run_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
CREATE INDEX IF NOT EXISTS idx_jobs_fit ON jobs(fit_score DESC);
CREATE INDEX IF NOT EXISTS idx_jobs_eligibility ON jobs(eligibility_band, geo_blocked);
CREATE INDEX IF NOT EXISTS idx_jobs_first_seen ON jobs(first_seen DESC);
"""


class JobStore:
    def __init__(self, path: str = "jobs.db"):
        self.path = Path(path)

    def init(self) -> None:
        with self.conn() as conn:
            conn.executescript(SCHEMA)

    def conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    def save_jobs(self, jobs: list[dict]) -> list[dict]:
        new_jobs = []
        with self.conn() as conn:
            for job in jobs:
                stack_match = job.get("stack_match", [])
                stack_gaps = job.get("stack_gaps", [])
                red_flags = job.get("red_flags", [])
                row = (
                    job["id"],
                    job["url"],
                    job.get("source") or job.get("platform"),
                    job.get("platform"),
                    job.get("company"),
                    job.get("company_slug"),
                    job.get("title"),
                    job.get("location"),
                    1 if job.get("remote") else 0,
                    job.get("department"),
                    job.get("employment_type"),
                    (job.get("description") or "")[:8000],
                    (job.get("snippet") or "")[:2000],
                    job.get("query"),
                    job.get("eligibility_score", 50),
                    job.get("eligibility_band", "medium"),
                    job.get("geo_blocked", 0),
                    job.get("signal_reason", ""),
                    job.get("positive_signals", ""),
                    job.get("negative_signals", ""),
                    job.get("fit_score"),
                    job.get("apply_priority"),
                    job.get("seniority_match"),
                    json.dumps(stack_match) if not isinstance(stack_match, str) else stack_match,
                    json.dumps(stack_gaps) if not isinstance(stack_gaps, str) else stack_gaps,
                    json.dumps(red_flags) if not isinstance(red_flags, str) else red_flags,
                    job.get("one_line"),
                )
                try:
                    conn.execute(
                        """
                        INSERT INTO jobs (
                            id, url, source, platform, company, company_slug, title, location,
                            remote, department, employment_type, description, snippet, query,
                            eligibility_score, eligibility_band, geo_blocked, signal_reason,
                            positive_signals, negative_signals, fit_score, apply_priority,
                            seniority_match, stack_match, stack_gaps, red_flags, one_line
                        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                        """,
                        row,
                    )
                    new_jobs.append(job)
                except sqlite3.IntegrityError:
                    continue
        return new_jobs

    def update_score(self, job_id: str, score: dict) -> None:
        with self.conn() as conn:
            conn.execute(
                """
                UPDATE jobs
                SET fit_score = ?, apply_priority = ?, seniority_match = ?,
                    stack_match = ?, stack_gaps = ?, red_flags = ?, one_line = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (
                    score.get("score"),
                    score.get("apply_priority"),
                    score.get("seniority_match"),
                    json.dumps(score.get("stack_match", [])),
                    json.dumps(score.get("stack_gaps", [])),
                    json.dumps(score.get("red_flags", [])),
                    score.get("one_line"),
                    job_id,
                ),
            )

    def jobs_to_score(self, limit: int = 100) -> list[dict]:
        with self.conn() as conn:
            rows = conn.execute(
                """
                SELECT * FROM jobs
                WHERE geo_blocked = 0 AND fit_score IS NULL AND status = 'new'
                ORDER BY eligibility_score DESC, first_seen DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def mark_status(self, job_id: str, status: str) -> None:
        if status not in {"new", "applied", "archived"}:
            raise ValueError("Invalid status")
        with self.conn() as conn:
            conn.execute("UPDATE jobs SET status = ? WHERE id = ?", (status, job_id))

    def log_run(self, source: str, results_count: int, new_count: int) -> None:
        with self.conn() as conn:
            conn.execute(
                "INSERT INTO runs (source, results_count, new_count) VALUES (?, ?, ?)",
                (source, results_count, new_count),
            )

    def stats(self) -> dict:
        with self.conn() as conn:
            return {
                "total": conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0],
                "new": conn.execute("SELECT COUNT(*) FROM jobs WHERE status = 'new'").fetchone()[0],
                "applied": conn.execute("SELECT COUNT(*) FROM jobs WHERE status = 'applied'").fetchone()[0],
                "blocked": conn.execute("SELECT COUNT(*) FROM jobs WHERE geo_blocked = 1").fetchone()[0],
                "high": conn.execute("SELECT COUNT(*) FROM jobs WHERE apply_priority = 'high' AND status = 'new'").fetchone()[0],
            }
