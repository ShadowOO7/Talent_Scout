"""Public job feeds and common evidence representation."""

import html
import json
import math
import os
import re
import time
from datetime import date
from pathlib import Path
from typing import Literal

import httpx
from pydantic import AnyHttpUrl, BaseModel, Field, ValidationError

ROOT = Path(__file__).resolve().parent.parent
CURRENCY = dict(
    us="USD", gb="GBP", in_="INR", ca="CAD", au="AUD", de="EUR", fr="EUR", nl="EUR"
)
CURRENCY["in"] = CURRENCY.pop("in_")
FEED = "https://jobicy.com/api/v2/remote-jobs?count=100"


class Request(BaseModel, str_strip_whitespace=True):
    role: str = Field(max_length=90)
    location: str = Field(max_length=90)
    country: str = Field(default="us", pattern="^[a-z]{2}$")
    currency: str = Field(default="USD", pattern="^[A-Z]{3}$")
    seniority: str = Field(default="", max_length=30)
    mode: Literal["any", "remote", "on-site", "hybrid"] = "any"
    target: int = Field(default=20, ge=1, le=500)
    source: Literal["snapshot", "jobicy", "adzuna"] = "snapshot"


class Job(BaseModel, str_strip_whitespace=True):
    id: str = Field(min_length=1, max_length=120)
    title: str = Field(min_length=1, max_length=300)
    employer: str = Field(min_length=1, max_length=250)
    location: str = Field(min_length=1, max_length=500)
    url: AnyHttpUrl
    posted: date
    text: str
    low: float | None = None
    high: float | None = None
    currency: str = ""
    period: str = ""
    pay_note: str = "missing"


def clean(s):
    return " ".join(html.unescape(re.sub("<[^>]*>", " ", s)).split())


def normalize(raw, source, country, asof):
    if source == "adzuna":
        values = (
            raw["title"],
            raw["company"]["display_name"],
            raw["location"]["display_name"],
            raw["redirect_url"],
            raw["created"],
            raw.get("description", ""),
        )
        predicted = str(raw.get("salary_is_predicted", "0")).lower() in ("1", "true")
        lo, hi = raw.get("salary_min"), raw.get("salary_max")
        cur, period = CURRENCY.get(country, ""), "yearly"
    else:
        if raw.get("expiryDate") and date.fromisoformat(raw["expiryDate"][:10]) < asof:
            return None
        values = (
            raw["jobTitle"],
            raw["companyName"],
            raw["jobGeo"],
            raw["url"],
            raw["pubDate"],
            raw.get("jobDescription", ""),
        )
        predicted = False
        lo, hi = raw.get("salaryMin"), raw.get("salaryMax")
        cur, period = raw.get("salaryCurrency") or "", raw.get("salaryPeriod") or ""
    title, company, location, url, posted, desc = values
    if not raw["id"]:
        raise ValueError
    job = Job(
        id=str(raw["id"]),
        title=clean(title),
        employer=clean(company),
        location=clean(location),
        url=url,
        posted=posted[:10],
        text=clean(desc or "")[:5000],
        currency=str(cur).upper(),
        period=str(period).lower(),
    )
    if predicted:
        job.pay_note = "predicted"
    elif lo is not None or hi is not None:
        job.pay_note = "invalid or incomplete"
        try:
            a, b = float(lo), float(hi)
            if (
                not isinstance(lo, bool)
                and not isinstance(hi, bool)
                and 0 < a <= b < 1e10
                and math.isfinite(b)
            ):
                job.low, job.high, job.pay_note = a, b, "reported"
        except (TypeError, ValueError, OverflowError):
            pass
    return job


def get_json(url, params=None):
    for attempt in range(3):
        try:
            response = httpx.get(url, params=params, timeout=10)
            status = response.status_code
            if status == 200:
                data = response.json()
                if not isinstance(data, dict):
                    raise ValueError
                return data
            error = f"HTTP {status}"
            if status not in (408, 429) and status < 500:
                break
            try:
                delay = float(response.headers.get("Retry-After", 2**attempt))
            except ValueError:
                break
            if not 0 <= delay <= 8:
                break
        except ImportError:
            raise RuntimeError("Missing network transport dependency") from None
        except httpx.RequestError:
            error, delay = "connection error or timeout", 2**attempt
        except ValueError:
            error, delay = "invalid provider response", 2**attempt
        if attempt < 2:
            time.sleep(delay)
    raise RuntimeError(error)


def words(text):
    return re.findall(r"[\w+#]+", text.casefold())


def contains(text, term):
    return bool(words(term)) and (" " + " ".join(words(term)) + " ") in (
        " " + " ".join(words(text)) + " "
    )


def matches(j, r, titles, days, asof):
    if not 0 <= (asof - j.posted).days <= days:
        return False
    if not any(contains(j.title, t) for t in titles):
        return False
    aliases = {
        "bangalore": "bengaluru",
        "bengaluru": "bangalore",
        "united states": "usa",
        "usa": "united states",
    }
    if not any(
        contains(j.location, loc)
        for loc in (r.location, aliases.get(r.location.lower(), ""))
    ):
        return False
    if r.seniority and not contains(j.title, r.seniority):
        return False
    if r.source != "adzuna":
        return r.mode in ("any", "remote")
    return r.mode == "any" or contains(j.title + " " + j.text, r.mode)


class Feed:
    """One cache per run. Never send API keys to the model or checkpoint."""

    def __init__(self):
        self.cached = None
        self.blocked = None

    def fetch(self, r, titles, days, asof):
        rows, notes = [], []
        if self.blocked:
            return [], [self.blocked]
        try:
            if r.source == "snapshot":
                rows = json.loads((ROOT / "samples/feed.json").read_text())
                if not isinstance(rows, list):
                    raise ValueError
            elif r.source == "jobicy":
                if self.cached is None:
                    self.cached = get_json(FEED)["jobs"]
                if not isinstance(self.cached, list):
                    raise ValueError
                rows = self.cached
            else:
                if r.country not in CURRENCY:
                    raise RuntimeError("Unsupported country")
                app, key = os.getenv("ADZUNA_APP_ID"), os.getenv("ADZUNA_APP_KEY")
                if not app or not key:
                    raise RuntimeError("Missing Adzuna credentials")
                for title in titles:
                    for page in range(1, min(4, (r.target + 49) // 50 + 1)):
                        data = get_json(
                            f"https://api.adzuna.com/v1/api/jobs/{r.country}/search/{page}",
                            dict(
                                app_id=app,
                                app_key=key,
                                what=title,
                                where=r.location,
                                max_days_old=days,
                                results_per_page=50,
                                sort_by="date",
                            ),
                        )
                        chunk = data["results"]
                        if not isinstance(chunk, list):
                            raise ValueError
                        rows.extend(chunk)
                        if len(chunk) < 50:
                            break
        except (RuntimeError, OSError, ValueError, KeyError, TypeError) as e:
            self.blocked = (
                str(e) if isinstance(e, RuntimeError) else "Invalid or unavailable feed"
            )
            notes.append(self.blocked)
        found = []
        bad = 0
        for raw in rows:
            try:
                j = (
                    Job.model_validate(raw)
                    if r.source == "snapshot"
                    else normalize(raw, r.source, r.country, asof)
                )
                if j and matches(j, r, titles, days, asof):
                    found.append(j.model_dump(mode="json"))
            except (
                ValidationError,
                KeyError,
                ValueError,
                TypeError,
                AttributeError,
                IndexError,
            ):
                bad += 1
        if bad:
            notes.append(f"Skipped {bad} malformed rows in this fetch.")
        return found, notes


def dedupe(rows):
    seen = set()
    result = []
    for j in sorted(rows, key=lambda x: x["posted"], reverse=True):
        keys = {
            ("id", j["id"]),
            ("url", j["url"].split("#")[0]),
            ("job", *(tuple(words(j[k])) for k in ("title", "employer", "location"))),
        }
        if seen.isdisjoint(keys):
            result.append(j)
        seen.update(keys)
    return result
