import asyncio
import hashlib
import os
from typing import Any

import aiohttp
import requests


HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; JobHuntKit/1.0)"}


def job_id(source: str, url: str) -> str:
    return f"{source}:{hashlib.md5(url.encode()).hexdigest()}"


def normalize(source: str, url: str, title: str, **kwargs: Any) -> dict:
    return {
        "id": kwargs.pop("id", job_id(source, url)),
        "url": url,
        "source": source,
        "platform": kwargs.pop("platform", source),
        "title": title or "Untitled",
        "company": kwargs.pop("company", ""),
        "company_slug": kwargs.pop("company_slug", ""),
        "location": kwargs.pop("location", ""),
        "remote": kwargs.pop("remote", "remote" in (kwargs.get("location", "") or "").lower()),
        "department": kwargs.pop("department", ""),
        "employment_type": kwargs.pop("employment_type", ""),
        "description": kwargs.pop("description", ""),
        "snippet": kwargs.pop("snippet", ""),
        "query": kwargs.pop("query", ""),
    }


def serpapi_search(queries: list[str], freshness: str = "d3", num_results: int = 20) -> list[dict]:
    key = os.environ.get("SERPAPI_KEY", "")
    if not key or not queries:
        return []

    all_jobs = []
    for query in queries:
        try:
            response = requests.get(
                "https://serpapi.com/search",
                params={"engine": "google", "q": query, "api_key": key, "num": num_results, "tbs": f"qdr:{freshness}"},
                timeout=30,
            )
            response.raise_for_status()
        except requests.RequestException:
            continue

        for item in response.json().get("organic_results", []):
            url = item.get("link", "")
            if not url:
                continue
            source = next((domain for domain in [
                "lever.co", "greenhouse.io", "ashbyhq.com", "workable.com",
                "bamboohr.com", "weworkremotely.com", "remoteok.com", "wellfound.com"
            ] if domain in url), "search")
            all_jobs.append(normalize(
                source,
                url,
                item.get("title", ""),
                snippet=item.get("snippet", ""),
                query=query,
                remote="remote" in f"{item.get('title', '')} {item.get('snippet', '')}".lower(),
            ))
    return all_jobs


def direct_ats_jobs(sources: list[dict]) -> list[dict]:
    jobs = []
    for source in sources:
        platform = source.get("platform")
        company = source.get("company")
        name = source.get("name") or company
        if platform == "ashby":
            jobs.extend(fetch_ashby(company, name))
        elif platform == "greenhouse":
            jobs.extend(fetch_greenhouse(company, name))
        elif platform == "lever":
            jobs.extend(fetch_lever(company, name))
    return jobs


def fetch_ashby(company: str, name: str) -> list[dict]:
    try:
        response = requests.get(f"https://api.ashbyhq.com/posting-api/job-board/{company}", timeout=20)
        response.raise_for_status()
    except requests.RequestException:
        return []
    output = []
    for item in response.json().get("jobs", []):
        location = item.get("locationName") or item.get("location") or ""
        is_remote = bool(item.get("isRemote")) or (item.get("workplaceType") or "").lower() == "remote" or "remote" in location.lower()
        url = item.get("jobUrl") or f"https://jobs.ashbyhq.com/{company}/{item.get('id', '')}"
        output.append(normalize(
            "ashby",
            url,
            item.get("title", ""),
            platform="ashby",
            company=name,
            company_slug=company,
            location=location,
            remote=is_remote,
            description=item.get("descriptionHtml") or "",
            employment_type=item.get("employmentType") or "",
        ))
    return output


def fetch_greenhouse(company: str, name: str) -> list[dict]:
    try:
        response = requests.get(f"https://boards-api.greenhouse.io/v1/boards/{company}/jobs?content=true", timeout=20)
        response.raise_for_status()
    except requests.RequestException:
        return []
    output = []
    data = response.json()
    for item in data.get("jobs", []):
        location = (item.get("location") or {}).get("name", "")
        url = item.get("absolute_url", "")
        output.append(normalize(
            "greenhouse",
            url,
            item.get("title", ""),
            id=f"greenhouse:{company}:{item.get('id', '')}",
            platform="greenhouse",
            company=data.get("name") or name,
            company_slug=company,
            location=location,
            remote="remote" in location.lower(),
            description=item.get("content") or "",
            department=(item.get("departments") or [{}])[0].get("name", ""),
        ))
    return output


def fetch_lever(company: str, name: str) -> list[dict]:
    try:
        response = requests.get(f"https://api.lever.co/v0/postings/{company}?mode=json", timeout=20)
        response.raise_for_status()
    except requests.RequestException:
        return []
    output = []
    for item in response.json():
        categories = item.get("categories") or {}
        location = categories.get("location", "")
        url = item.get("hostedUrl") or item.get("applyUrl") or ""
        output.append(normalize(
            "lever",
            url,
            item.get("text", ""),
            id=f"lever:{company}:{item.get('id', '')}",
            platform="lever",
            company=name,
            company_slug=company,
            location=location,
            remote=(item.get("workplaceType") or "").lower() == "remote" or "remote" in location.lower(),
            description=item.get("descriptionPlain") or item.get("description") or "",
            department=categories.get("department", ""),
            employment_type=categories.get("commitment", ""),
        ))
    return output


async def bulk_ats_jobs(slugs: dict[str, list[str]], concurrency: int = 25) -> list[dict]:
    semaphore = asyncio.Semaphore(concurrency)

    async def one(platform: str, slug: str) -> list[dict]:
        async with semaphore:
            if platform == "greenhouse":
                return await async_greenhouse(slug)
            if platform == "lever":
                return await async_lever(slug)
            if platform == "bamboohr":
                return await async_bamboohr(slug)
            return []

    tasks = [one(platform, slug) for platform, values in slugs.items() for slug in values]
    results = await asyncio.gather(*tasks) if tasks else []
    return [job for batch in results for job in batch]


async def async_greenhouse(slug: str) -> list[dict]:
    url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"
    async with aiohttp.ClientSession(headers=HEADERS, timeout=aiohttp.ClientTimeout(total=20)) as session:
        try:
            async with session.get(url) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json()
        except Exception:
            return []
    return [
        normalize(
            "greenhouse",
            item.get("absolute_url", ""),
            item.get("title", ""),
            id=f"greenhouse:{slug}:{item.get('id', '')}",
            platform="greenhouse",
            company=data.get("name") or slug,
            company_slug=slug,
            location=(item.get("location") or {}).get("name", ""),
            remote="remote" in ((item.get("location") or {}).get("name", "").lower()),
            description=item.get("content") or "",
            department=(item.get("departments") or [{}])[0].get("name", "") if item.get("departments") else "",
        )
        for item in data.get("jobs", [])
        if item.get("absolute_url")
    ]


async def async_lever(slug: str) -> list[dict]:
    url = f"https://api.lever.co/v0/postings/{slug}?mode=json"
    async with aiohttp.ClientSession(headers=HEADERS, timeout=aiohttp.ClientTimeout(total=20)) as session:
        try:
            async with session.get(url) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json()
        except Exception:
            return []
    output = []
    for item in data:
        categories = item.get("categories") or {}
        location = categories.get("location", "")
        output.append(normalize(
            "lever",
            item.get("hostedUrl", ""),
            item.get("text", ""),
            id=f"lever:{slug}:{item.get('id', '')}",
            platform="lever",
            company=slug,
            company_slug=slug,
            location=location,
            remote=(item.get("workplaceType") or "").lower() == "remote" or "remote" in location.lower(),
            description=item.get("descriptionPlain") or "",
            department=categories.get("department", ""),
            employment_type=categories.get("commitment", ""),
        ))
    return [job for job in output if job.get("url")]


async def async_bamboohr(slug: str) -> list[dict]:
    list_url = f"https://{slug}.bamboohr.com/careers/list"
    async with aiohttp.ClientSession(headers=HEADERS, timeout=aiohttp.ClientTimeout(total=20)) as session:
        try:
            async with session.get(list_url, headers={**HEADERS, "Accept": "application/json"}) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json()
        except Exception:
            return []
    output = []
    for item in data.get("result", []):
        location = ((item.get("location") or {}).get("city") or "")
        job_opening_id = item.get("id", "")
        output.append(normalize(
            "bamboohr",
            f"https://{slug}.bamboohr.com/careers/{job_opening_id}",
            item.get("jobOpeningName", ""),
            id=f"bamboohr:{slug}:{job_opening_id}",
            platform="bamboohr",
            company=item.get("companyName") or slug,
            company_slug=slug,
            location=location,
            remote="remote" in location.lower(),
            department=((item.get("department") or {}).get("label") if isinstance(item.get("department"), dict) else "") or "",
            employment_type=item.get("employmentStatusLabel", ""),
        ))
    return output
