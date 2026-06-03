import json
import os
from pathlib import Path


DEFAULT_CONFIG = {
    "profile_name": "Job Seeker",
    "target_roles": [],
    "skills": [],
    "locations": {"preferred": ["worldwide", "global", "remote"], "blocked": []},
    "cv_text": "",
    "search": {"freshness": "d3", "queries": []},
    "ats_sources": [],
    "bulk_slugs": {"greenhouse": [], "lever": [], "bamboohr": []},
}


def load_env(path: str | Path = ".env") -> None:
    env_path = Path(path)
    if not env_path.exists():
        return
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def load_config(path: str | None = None) -> dict:
    config_path = Path(path or os.environ.get("JOBHUNT_CONFIG", "config/profile.example.json"))
    data = {}
    if config_path.exists():
        data = json.loads(config_path.read_text())

    config = DEFAULT_CONFIG | data
    config["search"] = DEFAULT_CONFIG["search"] | data.get("search", {})
    config["locations"] = DEFAULT_CONFIG["locations"] | data.get("locations", {})
    config["bulk_slugs"] = DEFAULT_CONFIG["bulk_slugs"] | data.get("bulk_slugs", {})
    return config


def db_path() -> str:
    return os.environ.get("JOBHUNT_DB", "jobs.db")
