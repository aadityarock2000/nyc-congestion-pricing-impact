"""Minimal client for Socrata open-data portals (data.ny.gov, data.transportation.gov).

All heavy lifting is pushed to the server with SoQL `group by`: the subway table has more than
160 million rows, but the daily aggregates we need are a few thousand rows per month.
"""

from __future__ import annotations

import io
import logging
import os
import time

import pandas as pd
import requests

log = logging.getLogger(__name__)

NY = "data.ny.gov"
US = "data.transportation.gov"
PAGE_LIMIT = 1_000_000


class SocrataError(RuntimeError):
    pass


def query(domain: str, dataset: str, *, timeout: int = 90, retries: int = 5, **clauses):
    """Run a SoQL query and return a DataFrame. `clauses` are select/where/group/order."""
    params = {f"${k}": v for k, v in clauses.items()}
    params.setdefault("$limit", PAGE_LIMIT)
    headers = {"Connection": "close"}  # long-lived connections to the portal tend to stall
    if token := os.environ.get("SOCRATA_APP_TOKEN"):  # optional, raises the rate limit
        headers["X-App-Token"] = token
    url = f"https://{domain}/resource/{dataset}.csv"
    last = "no attempt made"
    began = time.time()
    for attempt in range(retries):
        if attempt:
            log.warning("%s: retry %d after %s", dataset, attempt, last[:200])
            time.sleep(2**attempt)
        try:
            r = requests.get(url, params=params, headers=headers, timeout=timeout)
        except requests.RequestException as exc:
            last = repr(exc)
            continue
        if r.status_code == 200:
            df = pd.read_csv(io.StringIO(r.text))
            if len(df) >= params["$limit"]:
                raise SocrataError(f"{dataset}: hit the row limit, the result is truncated")
            log.info("%s: %d rows in %.0fs", dataset, len(df), time.time() - began)
            return df
        last = f"HTTP {r.status_code}: {r.text[:300]}"
        if 400 <= r.status_code < 500 and r.status_code != 429:
            break  # a malformed query will not fix itself
    raise SocrataError(f"{domain}/{dataset}: {last}")
