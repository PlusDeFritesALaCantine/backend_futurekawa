import httpx
from typing import Any

TIMEOUT = 5.0


async def _get(url: str, params: dict | None = None) -> Any:
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        r = await client.get(url, params=params)
        r.raise_for_status()
        return r.json()


async def fetch_country_summary(country_id: int, base_url: str) -> dict:
    params = {"country_id": country_id}
    try:
        country = await _get(f"{base_url}/countries/{country_id}")
        batches = await _get(f"{base_url}/batches", params)
        alerts = await _get(f"{base_url}/alerts", params)
        latest = await _get(f"{base_url}/measurements/latest", params)
        return {
            "id": country_id,
            "name": country["name"],
            "status": "ok",
            "batch_count": len(batches),
            "alert_count": len(alerts.get("problematic_batches", []))
            + len(alerts.get("out_of_range_measurements", [])),
            "latest_measurement": max(latest, key=lambda m: m["timestamp"] or "") if latest else None,
        }
    except Exception:
        return {
            "id": country_id,
            "name": None,
            "status": "unavailable",
            "batch_count": None,
            "alert_count": None,
            "latest_measurement": None,
        }


async def relay(method: str, url: str, *, params: dict | None = None,
                json_body: Any = None) -> httpx.Response:
    """Relays a call to a country API and returns the raw response.

    Does not raise on an error status: a 409/422 from the country API must reach
    the front-end as is, not disguised as a 503 "country unavailable".
    """
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        return await client.request(method, url, params=params, json=json_body)
