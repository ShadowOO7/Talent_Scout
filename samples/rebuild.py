"""Rebuild the compact historical fixture from a local Jobicy JSON response."""

import json
import re
import sys
from datetime import date
from pathlib import Path

from scout.source import normalize, contains
from scout.report import ALIASES


def compact(raw):
    result = []
    for row in raw["jobs"]:
        job = normalize(row, "jobicy", "us", date(2026, 12, 12))
        if not job or not contains(job.location, "USA"):
            continue
        if not any(
            contains(job.title, t)
            for t in [
                "Account Executive",
                "Software Engineer",
                "Software Developer",
                "Fullstack Engineer",
            ]
        ):
            continue
        # Retain only verbatim matched terms instead of redistributing descriptions.
        terms = set()
        for aliases in ALIASES.values():
            for term in aliases:
                match = re.search(
                    r"(?<!\w)" + re.escape(term) + r"(?!\w)", job.text, re.I
                )
                if match:
                    terms.add(match.group())
        job.text = " | ".join(sorted(terms))
        result.append(job.model_dump(mode="json"))
    return result


if __name__ == "__main__":
    print(json.dumps(compact(json.loads(Path(sys.argv[1]).read_text())), indent=2))
