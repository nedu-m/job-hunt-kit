import argparse
import asyncio

from .config import db_path, load_config, load_env
from .eligibility import classify, role_matches
from .notifier import send_telegram
from .scorer import CVScorer
from .sources import bulk_ats_jobs, direct_ats_jobs, serpapi_search
from .storage import JobStore


def apply_filters(jobs: list[dict], config: dict) -> list[dict]:
    output = []
    for job in jobs:
        if not role_matches(job, config.get("target_roles", [])):
            continue
        job.update(classify(job))
        if job.get("geo_blocked"):
            continue
        output.append(job)
    return output


async def collect(config: dict, include_search: bool, include_direct: bool, include_bulk: bool) -> list[dict]:
    jobs = []
    if include_search:
        search = config.get("search", {})
        jobs.extend(serpapi_search(search.get("queries", []), search.get("freshness", "d3")))
    if include_direct:
        jobs.extend(direct_ats_jobs(config.get("ats_sources", [])))
    if include_bulk:
        jobs.extend(await bulk_ats_jobs(config.get("bulk_slugs", {})))
    return jobs


async def score_pending(store: JobStore, config: dict, limit: int) -> None:
    scorer = CVScorer(config.get("cv_text", ""), config.get("skills", []))
    jobs = store.jobs_to_score(limit=limit)
    for index, job in enumerate(jobs, 1):
        score = await scorer.score(job)
        store.update_score(job["id"], score)
        if index % 10 == 0:
            print(f"Scored {index}/{len(jobs)}")


async def run(args) -> None:
    load_env()
    config = load_config(args.config)
    store = JobStore(db_path())
    store.init()

    jobs = await collect(config, not args.no_search, not args.no_direct, not args.no_bulk)
    filtered = apply_filters(jobs, config)
    new_jobs = store.save_jobs(filtered)
    store.log_run("collect", len(jobs), len(new_jobs))

    print(f"Collected {len(jobs)} jobs, kept {len(filtered)}, saved {len(new_jobs)} new.")

    if args.score:
        await score_pending(store, config, args.score_limit)

    if args.notify:
        send_telegram(new_jobs)

    stats = store.stats()
    print(f"DB: {stats['total']} total | {stats['new']} new | {stats['high']} high | {stats['applied']} applied")


async def rescore(args) -> None:
    load_env()
    config = load_config(args.config)
    store = JobStore(db_path())
    store.init()
    await score_pending(store, config, args.limit)


def main() -> None:
    parser = argparse.ArgumentParser(description="Unified job hunting pipeline")
    sub = parser.add_subparsers(dest="command")

    run_parser = sub.add_parser("run", help="collect, filter, save, optionally score and notify")
    run_parser.add_argument("--config")
    run_parser.add_argument("--no-search", action="store_true")
    run_parser.add_argument("--no-direct", action="store_true")
    run_parser.add_argument("--no-bulk", action="store_true")
    run_parser.add_argument("--score", action="store_true")
    run_parser.add_argument("--score-limit", type=int, default=100)
    run_parser.add_argument("--notify", action="store_true")

    score_parser = sub.add_parser("score", help="score saved unscored jobs")
    score_parser.add_argument("--config")
    score_parser.add_argument("--limit", type=int, default=100)

    args = parser.parse_args()
    if args.command == "score":
        asyncio.run(rescore(args))
    else:
        asyncio.run(run(args))


if __name__ == "__main__":
    main()
