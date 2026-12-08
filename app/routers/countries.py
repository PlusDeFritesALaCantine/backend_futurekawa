"""Single entry point for the front-end, relayed to the country APIs.

Headquarters used to be a read-only aggregator: POST /lots and DELETE /lots
went from the front-end to it and got a 404, because no write route existed.
On Kubernetes it "worked" because the ingress silently sent those paths to the
country API — so the front-end wrote directly, contradicting the stated
architecture.

This module closes the gap: writes now go through headquarters, which relays
them while preserving the country API's status code.
"""

from datetime import datetime
from typing import Any, Optional

import httpx
from fastapi import APIRouter, Body, HTTPException, Query, Response

from app.config import COUNTRY_URLS
from app.services.aggregator import fetch_alerts, fetch_batches, relay

router = APIRouter(prefix="/countries", tags=["countries"])


def _get_url(country: str) -> str:
    if country not in COUNTRY_URLS:
        raise HTTPException(status_code=404, detail=f"Unknown country '{country}'")
    return COUNTRY_URLS[country]


async def _relay(country: str, method: str, path: str, *,
                 params: dict | None = None, body: Any = None) -> Response | Any:
    """Relays and translates: unreachable -> 503, business error -> original code."""
    url = _get_url(country) + path
    clean = {k: v for k, v in (params or {}).items() if v is not None}
    try:
        response = await relay(method, url, params=clean, json_body=body)
    except httpx.RequestError:
        raise HTTPException(status_code=503, detail=f"API {country} unavailable")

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
    return [{"name": c, "url": url} for c, url in COUNTRY_URLS.items()]


# --- Batches: read and write ----------------------------------------------

@router.get("/{country}/batches")
async def country_batches(country: str):
    url = _get_url(country)
    try:
        return await fetch_batches(url, country)
    except Exception:
        raise HTTPException(status_code=503, detail=f"API {country} unavailable")


@router.post("/{country}/batches", status_code=201)
async def create_batch(country: str, batch: dict = Body(...)):
    """The country in the URL wins: a Colombian batch cannot be created through
    the Brazilian API."""
    return await _relay(country, "POST", "/batches", body={**batch, "country": country})


@router.patch("/{country}/batches/{batch_id}")
async def update_batch(country: str, batch_id: str, update: dict = Body(...)):
    return await _relay(country, "PATCH", f"/batches/{batch_id}", body=update)


@router.delete("/{country}/batches/{batch_id}", status_code=204)
async def delete_batch(country: str, batch_id: str):
    return await _relay(country, "DELETE", f"/batches/{batch_id}")


@router.get("/{country}/batches/{batch_id}/measures")
async def batch_measures(country: str, batch_id: str):
    return await _relay(country, "GET", f"/batches/{batch_id}/measures")


# --- Measures: paginated --------------------------------------------------

@router.get("/{country}/measures")
async def country_measures(
    country: str,
    warehouse_id: Optional[str] = None,
    batch_id: Optional[str] = None,
    start: Optional[datetime] = None,
    end: Optional[datetime] = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    """Relays the pagination as is. Headquarters no longer pulls a country's
    whole history to hand it back to the browser."""
    return await _relay(country, "GET", "/measures", params={
        "warehouse_id": warehouse_id,
        "batch_id": batch_id,
        "start": start.isoformat() if start else None,
        "end": end.isoformat() if end else None,
        "limit": limit,
        "offset": offset,
    })


@router.get("/{country}/measures/latest")
async def latest_measures(country: str):
    """One reading per warehouse, the most recent.

    Spares the pages that only need the current state (batch list, dashboard)
    from pulling the country's whole history to keep one row per warehouse.
    """
    return await _relay(country, "GET", "/measures/latest")


# --- Alerts ---------------------------------------------------------------

@router.get("/{country}/alerts")
async def country_alerts(country: str):
    url = _get_url(country)
    try:
        return await fetch_alerts(url, country)
    except Exception:
        raise HTTPException(status_code=503, detail=f"API {country} unavailable")


@router.get("/{country}/alerts/journal")
async def alert_journal(
    country: str,
    status: Optional[str] = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    return await _relay(country, "GET", "/alerts/journal", params={
        "country": country, "status": status, "limit": limit, "offset": offset,
    })


@router.post("/{country}/alerts/sync")
async def sync_alerts(country: str):
    return await _relay(country, "POST", "/alerts/sync", params={"country": country})


@router.patch("/{country}/alerts/{alert_id}/acknowledge")
async def acknowledge_alert(country: str, alert_id: str, body: dict | None = Body(None)):
    return await _relay(country, "PATCH", f"/alerts/{alert_id}/acknowledge", body=body or {})


@router.patch("/{country}/alerts/{alert_id}/resolve")
async def resolve_alert(country: str, alert_id: str):
    return await _relay(country, "PATCH", f"/alerts/{alert_id}/resolve")


# --- Settings -------------------------------------------------------------

@router.get("/{country}/parameters")
async def read_parameters(country: str):
    return await _relay(country, "GET", f"/parameters/country/{country}")


@router.patch("/{country}/parameters")
async def update_parameters(country: str, update: dict = Body(...)):
    return await _relay(country, "PATCH", f"/parameters/country/{country}", body=update)
