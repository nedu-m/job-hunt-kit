import re
from bs4 import BeautifulSoup


HARD_RESTRICTIONS = [
    (r"\bus only\b|\busa only\b|\bunited states only\b", "US-only hiring"),
    (r"\buk only\b|\bunited kingdom only\b", "UK-only hiring"),
    (r"\beu only\b|\beurope only\b|\beea only\b", "EU-only hiring"),
    (r"\bcanada only\b", "Canada-only hiring"),
    (r"\baustralia only\b|\bnew zealand only\b", "ANZ-only hiring"),
    (r"\blatam only\b|\blatin america only\b", "LATAM-only hiring"),
    (r"\bmust reside in\b|\bmust be located in\b|\bcandidates? must be based in\b", "Residency restricted"),
    (r"\bauthorized to work in the (us|usa|united states|uk|eu|canada)\b", "Work authorization restricted"),
    (r"\brequires?.*security clearance\b|\btop secret\b|\bsecret clearance\b", "Security clearance required"),
]

LOCATION_SPECIFIC = [
    (r"\b(remote|work from home|work from anywhere)\b.{0,35}\b(us|usa|united states|north america|canada|uk|united kingdom|eu|europe|latam|india|australia|new zealand)\b", "Region-limited remote"),
    (r"\b(us|usa|united states|north america|canada|uk|united kingdom|eu|europe|latam|india|australia|new zealand)\b.{0,25}\bremote\b", "Region-limited remote"),
    (r"\bon[- ]?site\b|\bin[- ]office\b|\bhybrid\b", "Not fully remote"),
]

POSITIVE_SIGNALS = [
    (r"\bworldwide\b", "Worldwide"),
    (r"\bglobal\b", "Global"),
    (r"\bwork from anywhere\b", "Work from anywhere"),
    (r"\banywhere in the world\b", "Anywhere in the world"),
    (r"\bdistributed\b", "Distributed team"),
    (r"\basync\b", "Async culture"),
    (r"\bcontract(or)?\b", "Contract-friendly"),
    (r"\bdeel\b|\bremote\.com\b|\bemployer of record\b|\beor\b", "Global payroll"),
    (r"\bafrica\b|\bnigeria\b|\bemea\b", "Africa/EMEA signal"),
]

REMOTE_SIGNALS = [
    (r"\bremote\b", "Remote"),
    (r"\bwork from home\b", "Work from home"),
    (r"\btelecommut(e|ing)\b", "Telecommute"),
    (r"\bdistributed\b", "Distributed team"),
]


def clean_html(value: str) -> str:
    try:
        return BeautifulSoup(value or "", "html.parser").get_text(separator=" ")
    except Exception:
        return value or ""


def dedupe(values: list[str]) -> list[str]:
    seen = set()
    output = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            output.append(value)
    return output


def classify(job: dict) -> dict:
    text = " ".join([
        job.get("title") or "",
        job.get("company") or "",
        job.get("location") or "",
        job.get("employment_type") or "",
        clean_html(job.get("description") or job.get("snippet") or ""),
        job.get("url") or "",
    ]).lower()

    hard = [label for pattern, label in HARD_RESTRICTIONS if re.search(pattern, text)]
    location = [label for pattern, label in LOCATION_SPECIFIC if re.search(pattern, text)]
    positive = [label for pattern, label in POSITIVE_SIGNALS if re.search(pattern, text)]
    remote = [label for pattern, label in REMOTE_SIGNALS if re.search(pattern, text)]

    negative = dedupe(hard + location)
    positive = dedupe(positive + remote)
    is_remote = bool(remote or job.get("remote"))
    geo_blocked = bool(negative) or not is_remote

    score = 50
    score += len(positive) * 8
    score -= len(negative) * 18
    if not is_remote:
        score -= 25
    if any(signal in positive for signal in ["Worldwide", "Global", "Work from anywhere", "Africa/EMEA signal"]):
        score += 12
    if geo_blocked:
        score = min(score, 25)
    score = max(0, min(100, score))

    if geo_blocked:
        band = "blocked"
    elif score >= 75:
        band = "high"
    elif score >= 50:
        band = "medium"
    else:
        band = "low"

    return {
        "eligibility_score": score,
        "eligibility_band": band,
        "geo_blocked": 1 if geo_blocked else 0,
        "signal_reason": negative[0] if negative else positive[0] if positive else "No clear remote signal",
        "positive_signals": "|".join(positive[:6]),
        "negative_signals": "|".join(negative[:6]),
    }


def role_matches(job: dict, target_roles: list[str]) -> bool:
    if not target_roles:
        return True
    title = (job.get("title") or "").lower()
    description = clean_html(job.get("description") or job.get("snippet") or "").lower()
    text = f"{title} {description}"
    return any(role.lower() in text for role in target_roles)
