import aiohttp
import json
import os
from bs4 import BeautifulSoup


PROMPT = """You are a strict job-fit scorer. Return only valid JSON.

Candidate profile:
{cv}

Job:
Title: {title}
Company: {company}
Location: {location}
Employment: {employment_type}

Description:
{description}

Return:
{{
  "score": <1-10 integer>,
  "seniority_match": <"too junior"|"good match"|"too senior">,
  "stack_match": ["matched skill"],
  "stack_gaps": ["missing skill"],
  "red_flags": ["concern"],
  "apply_priority": <"high"|"medium"|"low"|"skip">,
  "one_line": "<short reason>"
}}
"""


class CVScorer:
    API_URL = "https://api.anthropic.com/v1/messages"
    MODEL = "claude-haiku-4-5-20251001"

    def __init__(self, cv_text: str, skills: list[str] | None = None):
        self.cv_text = cv_text or ""
        self.skills = skills or []
        self.api_key = os.environ.get("ANTHROPIC_API_KEY", "")

    async def score(self, job: dict) -> dict:
        if not self.api_key or not self.cv_text:
            return self.fallback(job)

        prompt = PROMPT.format(
            cv=self.cv_text,
            title=job.get("title", ""),
            company=job.get("company", ""),
            location=job.get("location", ""),
            employment_type=job.get("employment_type", ""),
            description=self.clean(job.get("description") or job.get("snippet") or "")[:3500],
        )
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.API_URL,
                    headers={
                        "x-api-key": self.api_key,
                        "anthropic-version": "2023-06-01",
                        "content-type": "application/json",
                    },
                    json={
                        "model": self.MODEL,
                        "max_tokens": 600,
                        "messages": [{"role": "user", "content": prompt}],
                    },
                    timeout=aiohttp.ClientTimeout(total=30),
                ) as resp:
                    if resp.status != 200:
                        return self.fallback(job)
                    data = await resp.json()
                    text = data["content"][0]["text"].replace("```json", "").replace("```", "").strip()
                    return json.loads(text)
        except Exception:
            return self.fallback(job)

    def fallback(self, job: dict) -> dict:
        text = self.clean(" ".join([
            job.get("title") or "",
            job.get("description") or "",
            job.get("snippet") or "",
        ])).lower()
        skills = self.skills or ["react", "typescript", "node", "api", "salesforce", "hubspot", "zapier", "make"]
        matches = [skill for skill in skills if skill.lower() in text]
        score = min(3 + len(matches), 9)
        return {
            "score": score,
            "seniority_match": "good match",
            "stack_match": matches[:8],
            "stack_gaps": [],
            "red_flags": [],
            "apply_priority": "high" if score >= 8 else "medium" if score >= 6 else "low",
            "one_line": f"Keyword match: {', '.join(matches[:4]) or 'no configured skills found'}",
        }

    def clean(self, value: str) -> str:
        try:
            return BeautifulSoup(value or "", "html.parser").get_text(separator=" ")
        except Exception:
            return value or ""
