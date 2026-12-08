"""Single entry point for the front-end, relayed to the country APIs.

Countries are identified by their database id (country.id). Every call is
relayed to that country's API with `country_id` as a filter, preserving the
country API's status code (409/422 stay 409/422; only unreachable -> 503).
"""
import asyncio
from datetime import datetime
from typing import Any, Optional

import httpx
from fastapi import APIRouter, Body, HTTPException, Query, Response

from app.config import COUNTRY_URLS
from app.services.aggregator import relay

router = APIRouter(prefix="/countries", tags=["countries"])


def _get_url(country_id: int) -> str:
    if country_id not in COUNTRY_URLS:
        raise HTTPException(status_code=404, detail=f"Unknown country {country_id}")
    return COUNTRY_URLS[country_id]


async def _relay(country_id: int, method: str, path: str, *,
                 params: dict | None = None, body: Any = None) -> Response | Any:
    url = _get_url(country_id) + path
    clean = {k: v for k, v in (params or {}).items() if v is not None}
    try:
        response = await relay(method, url, params=clean, json_body=body)
    except httpx.RequestError:
        raise HTTPException(status_code=503, detail=f"API of country {country_id} unavailable")

    if response.status_code == 204:
        return Response(status_code=204)
    if response.status_code >= 400:
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise HTTPException(status_code=response.status_code, detail=detail)
    return response.json()


@router.get("")
async def list_countries():
    """Configured countries with their name read from their API (None if unreachable)."""
    async def one(country_id: int, url: str) -> dict:
        try:
            response = await relay("GET", f"{url}/countries/{country_id}")
            name = response.json().get("name") if response.status_code == 200 else None
        except httpx.RequestError:
            name = None
        return {"id": country_id, "name": name, "url": url}

    return list(await asyncio.gather(*(one(c, url) for c, url in COUNTRY_URLS.items())))


# --- Settings and reference data -------------------------------------------

@router.get("/{country_id}/parameters")
async def read_parameters(country_id: int):
    return await _relay(country_id, "GET", f"/countries/{country_id}")


@router.patch("/{country_id}/parameters")
async def update_parameters(country_id: int, update: dict = Body(...)):
    return await _relay(country_id, "PATCH", f"/countries/{country_id}", body=update)


@router.get("/{country_id}/warehouses")
async def list_warehouses(country_id: int):
    return await _relay(country_id, "GET", "/warehouses", params={"country_id": country_id})


@router.get("/{country_id}/farms")
async def list_farms(country_id: int):
    return await _relay(country_id, "GET", "/farms", params={"country_id": country_id})


# --- Batches ----------------------------------------------------------------

@router.get("/{country_id}/batches")
async def list_batches(country_id: int):
    return await _relay(country_id, "GET", "/batches", params={"country_id": country_id})


@router.post("/{country_id}/batches", status_code=201)
async def create_batch(country_id: int, batch: dict = Body(...)):
    return await _relay(country_id, "POST", "/batches", body=batch)


@router.patch("/{country_id}/batches/{batch_id}")
async def update_batch(country_id: int, batch_id: int, update: dict = Body(...)):
    return await _relay(country_id, "PATCH", f"/batches/{batch_id}", body=update)


@router.delete("/{country_id}/batches/{batch_id}", status_code=204)
async def delete_batch(country_id: int, batch_id: int):
    return await _relay(country_id, "DELETE", f"/batches/{batch_id}")


@router.get("/{country_id}/batches/{batch_id}/measurements")
async def batch_measurements(country_id: int, batch_id: int):
    return await _relay(country_id, "GET", f"/batches/{batch_id}/measurements")


# --- Measurements -----------------------------------------------------------

@router.get("/{country_id}/measurements")
async def list_measurements(
    country_id: int,
    warehouse_id: Optional[int] = None,
    sensor_id: Optional[int] = None,
    batch_id: Optional[int] = None,
    start: Optional[datetime] = None,
    end: Optional[datetime] = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    return await _relay(country_id, "GET", "/measurements", params={
        "country_id": country_id,
        "warehouse_id": warehouse_id,
        "sensor_id": sensor_id,
        "batch_id": batch_id,
        "start": start.isoformat() if start else None,
        "end": end.isoformat() if end else None,
        "limit": limit,
        "offset": offset,
    })


@router.get("/{country_id}/measurements/latest")
async def latest_measurements(country_id: int):
    return await _relay(country_id, "GET", "/measurements/latest", params={"country_id": country_id})


# --- Alerts -----------------------------------------------------------------

@router.get("/{country_id}/alerts")
async def current_alerts(country_id: int):
    return await _relay(country_id, "GET", "/alerts", params={"country_id": country_id})


@router.get("/{country_id}/alerts/journal")
async def alert_journal(
    country_id: int,
    status: Optional[str] = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    return await _relay(country_id, "GET", "/alerts/journal", params={
        "country_id": country_id, "status": status, "limit": limit, "offset": offset,
    })


@router.post("/{country_id}/alerts/sync")
async def sync_alerts(country_id: int):
    return await _relay(country_id, "POST", "/alerts/sync", params={"country_id": country_id})


@router.patch("/{country_id}/alerts/{alert_id}/end")
async def end_alert(country_id: int, alert_id: int, body: dict | None = Body(None)):
    return await _relay(country_id, "PATCH", f"/alerts/{alert_id}/end", body=body or {})
