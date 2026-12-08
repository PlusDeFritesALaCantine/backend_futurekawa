import httpx
from typing import Any

TIMEOUT = 5.0


async def _get(url: str) -> Any:
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        r = await client.get(url)
        r.raise_for_status()
        return r.json()


async def fetch_batches(base_url: str, country: str | None = None) -> list[dict]:
    url = f"{base_url}/batches"
    if country:
        url += f"?country={country}"
    return await _get(url)


async def fetch_latest_measures(base_url: str, country: str | None = None) -> list[dict]:
    url = f"{base_url}/measures/latest"
    if country:
        url += f"?country={country}"
    return await _get(url)


async def fetch_alerts(base_url: str, country: str | None = None) -> dict:
    url = f"{base_url}/alerts"
    if country:
        url += f"?country={country}"
    return await _get(url)


async def fetch_country_summary(country: str, base_url: str) -> dict:
    try:
        batches = await fetch_batches(base_url, country)
        alerts = await fetch_alerts(base_url, country)
        latest = await fetch_latest_measures(base_url, country)

        latest_measure = latest[0] if latest else None
        alert_count = (
            len(alerts.get("problematic_batches", []))
            + len(alerts.get("out_of_range_measures", []))
        )

        return {
            "name": country,
            "status": "ok",
            "batch_count": len(batches),
            "alert_count": alert_count,
            "latest_measure": latest_measure,
        }
    except Exception:
        return {
            "name": country,
            "status": "unavailable",
            "batch_count": None,
            "alert_count": None,
            "latest_measure": None,
        }


async def relay(method: str, url: str, *, params: dict | None = None,
                json_body: Any = None) -> httpx.Response:
    """Relays a call to a country API and returns the raw response.

    Unlike `_get`, does not raise on an error status: the caller decides what to
    do with it. A 409 "batch already exists" from the country API must reach the
    front-end as is, not disguised as a 503 — otherwise the user sees "country
    unavailable" while the service is answering perfectly well.
    """
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        return await client.request(method, url, params=params, json=json_body)
