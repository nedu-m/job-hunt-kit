import json
from pathlib import Path

from flask import Flask, redirect, render_template, request, url_for

from .config import db_path, load_env
from .storage import JobStore


load_env()
PROJECT_ROOT = Path(__file__).resolve().parents[1]
app = Flask(__name__, template_folder=str(PROJECT_ROOT / "templates"))
store = JobStore(db_path())
store.init()


def filters():
    return {
        "q": request.args.get("q", "").strip(),
        "status": request.args.get("status", "new").strip(),
        "priority": request.args.get("priority", "").strip(),
        "days": request.args.get("days", "14").strip(),
        "sort": request.args.get("sort", "best").strip(),
    }


@app.template_filter("json_list")
def json_list(value):
    try:
        return ", ".join(json.loads(value or "[]"))
    except Exception:
        return value or ""


@app.route("/")
def index():
    stats = store.stats()
    with store.conn() as conn:
        by_source = conn.execute(
            "SELECT source, COUNT(*) count FROM jobs WHERE geo_blocked = 0 GROUP BY source ORDER BY count DESC"
        ).fetchall()
        recent = conn.execute(
            """
            SELECT * FROM jobs
            WHERE geo_blocked = 0 AND status = 'new'
            ORDER BY COALESCE(fit_score, 0) DESC, eligibility_score DESC, first_seen DESC
            LIMIT 10
            """
        ).fetchall()
    return render_template("index.html", stats=stats, by_source=by_source, recent=recent)


@app.route("/jobs")
def jobs():
    f = filters()
    where = ["geo_blocked = 0"]
    params = []
    if f["status"] in {"new", "applied", "archived"}:
        where.append("status = ?")
        params.append(f["status"])
    if f["priority"] in {"high", "medium", "low", "skip"}:
        where.append("apply_priority = ?")
        params.append(f["priority"])
    if f["q"]:
        where.append("(title LIKE ? OR company LIKE ? OR description LIKE ? OR snippet LIKE ?)")
        params.extend([f"%{f['q']}%"] * 4)
    if f["days"].isdigit():
        where.append("first_seen >= DATETIME('now', ?)")
        params.append(f"-{int(f['days'])} days")

    order = "first_seen DESC" if f["sort"] == "newest" else "COALESCE(fit_score, 0) DESC, eligibility_score DESC, first_seen DESC"
    query = f"SELECT * FROM jobs WHERE {' AND '.join(where)} ORDER BY {order} LIMIT 300"
    with store.conn() as conn:
        rows = conn.execute(query, params).fetchall()
    return render_template("jobs.html", jobs=rows, filters=f)


@app.route("/view/<job_id>")
def view(job_id):
    with store.conn() as conn:
        row = conn.execute("SELECT url FROM jobs WHERE id = ?", (job_id,)).fetchone()
    return redirect(row["url"] if row else url_for("jobs"))


@app.route("/status/<job_id>/<status>", methods=["POST"])
def status(job_id, status):
    store.mark_status(job_id, status)
    return redirect(request.referrer or url_for("jobs"))


def main():
    app.run(host="0.0.0.0", port=5050, debug=False)


if __name__ == "__main__":
    main()
