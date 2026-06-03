# Job Hunt Kit

Job Hunt Kit is a single job-hunting project built from the useful parts of `job_hunter` and `job-monitor`.

It can:

- collect jobs from SerpAPI searches, direct ATS APIs, and bulk ATS slug scraping
- filter out location-restricted roles
- score jobs against a candidate profile or CV
- send Telegram alerts for new matches
- provide a local dashboard to review, open, apply, or skip jobs

## Quick Start

```bash
cd /Users/edu/Projects/job-hunt-kit
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
cp config/profile.example.json config/profile.json
```

Edit `config/profile.json` with the job seeker details:

- `target_roles`: role phrases that should match the title or description
- `skills`: fallback keywords used when AI scoring is unavailable
- `cv_text`: the profile or CV text used by Claude scoring
- `search.queries`: SerpAPI/Google discovery queries
- `ats_sources`: direct company boards to check
- `bulk_slugs`: ATS company slugs for Greenhouse, Lever, and BambooHR

## Usage

Run everything configured in the profile:

```bash
python -m jobhuntkit.cli run --config config/profile.json
```

Run only the direct and bulk ATS collectors:

```bash
python -m jobhuntkit.cli run --config config/profile.json --no-search
```

Run collection, score new jobs, and send Telegram alerts:

```bash
python -m jobhuntkit.cli run --config config/profile.json --score --notify
```

Score jobs that are already in the database:

```bash
python -m jobhuntkit.cli score --config config/profile.json --limit 100
```

Start the dashboard:

```bash
python -m jobhuntkit.web
```

Open `http://localhost:5050`.

## Dashboard

The dashboard gives a local review queue for saved jobs.

- `Dashboard` shows summary counts and the strongest current matches
- `Jobs` shows the full list with filters for search, status, priority, and age
- `Open` jumps to the original job link
- `Applied` marks the role as applied
- `Skip` archives the role

## Environment

`SERPAPI_KEY`
: Optional. Needed if you want Google/SerpAPI discovery results.

`ANTHROPIC_API_KEY`
: Optional. Enables Claude scoring. Without it, the project uses keyword-based fallback scoring.

`TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`
: Optional. Used for alerts when new matches are saved.

`JOBHUNT_DB`
: Optional. Defaults to `jobs.db`.

`JOBHUNT_CONFIG`
: Optional. Defaults to `config/profile.example.json` unless you point it at your own profile file.

## Typical Workflow

1. Copy `config/profile.example.json` to `config/profile.json`.
2. Edit the target roles, skills, CV text, and company slugs.
3. Run the collector daily or on a schedule.
4. Review new jobs in the dashboard.
5. Mark strong matches as applied and archive the rest.

## What Was Merged

From `job_hunter`:

- ATS scraping for BambooHR, Greenhouse, and Lever
- CV-based scoring
- apply/skip queue

From `job-monitor`:

- SerpAPI discovery
- direct ATS company checks
- Telegram notifications
- SQLite deduplication
- dashboard and filters
- location eligibility scoring

## Troubleshooting

If the dashboard will not start, check that the virtualenv is active and dependencies are installed.

If `python -m jobhuntkit.cli run` returns zero jobs, verify the profile file contains at least one collector source and one target role.

If scoring falls back to keywords, set `ANTHROPIC_API_KEY` in `.env`.

If search results are missing, check `SERPAPI_KEY` and the query strings in `config/profile.json`.
