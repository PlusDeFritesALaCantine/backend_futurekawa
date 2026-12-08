"""Writes relayed by headquarters to the country APIs.

These tests lock the relay and, above all, the status translation: a business
error from the country API must not be disguised as "country unavailable".
"""
import json

import httpx
import pytest
import respx

from app import config

BRAZIL_URL = "http://api_futurekawa:8001"

BATCH = {
    "id": "LOT-BR-009", "farm": "Fazenda Nova",
    "warehouse_id": "entrepot-bresil-1", "storage_date": "2026-09-01",
}


@pytest.fixture(autouse=True)
def patch_country_urls(monkeypatch):
    urls = {"brazil": BRAZIL_URL}
    monkeypatch.setattr(config, "COUNTRY_URLS", urls)
    import app.routers.countries as countries_router
    monkeypatch.setattr(countries_router, "COUNTRY_URLS", urls)


class TestBatchCreation:
    @respx.mock
    def test_creation_relayed(self, client):
        route = respx.post(f"{BRAZIL_URL}/batches").mock(
            return_value=httpx.Response(201, json={**BATCH, "country": "brazil", "status": "compliant"})
        )
        r = client.post("/countries/brazil/batches", json=BATCH)
        assert r.status_code == 201
        assert r.json()["id"] == "LOT-BR-009"
        assert route.called

    @respx.mock
    def test_url_country_wins(self, client):
        route = respx.post(f"{BRAZIL_URL}/batches").mock(
            return_value=httpx.Response(201, json={**BATCH, "country": "brazil", "status": "compliant"})
        )
        client.post("/countries/brazil/batches", json={**BATCH, "country": "colombia"})
        assert json.loads(route.calls[0].request.content)["country"] == "brazil"

    @respx.mock
    def test_business_conflict_stays_409(self, client):
        respx.post(f"{BRAZIL_URL}/batches").mock(
            return_value=httpx.Response(409, json={"detail": "Batch already exists"})
        )
        r = client.post("/countries/brazil/batches", json=BATCH)
        # Catching everything as 503 would make the user think the service is down.
        assert r.status_code == 409
        assert r.json()["detail"] == "Batch already exists"

    @respx.mock
    def test_country_api_unreachable(self, client):
        respx.post(f"{BRAZIL_URL}/batches").mock(side_effect=httpx.ConnectError("offline"))
        assert client.post("/countries/brazil/batches", json=BATCH).status_code == 503

    def test_unknown_country(self, client):
        assert client.post("/countries/germany/batches", json=BATCH).status_code == 404


class TestUpdateAndDelete:
    @respx.mock
    def test_patch_relayed(self, client):
        respx.patch(f"{BRAZIL_URL}/batches/LOT-BR-009").mock(
            return_value=httpx.Response(200, json={**BATCH, "country": "brazil",
                                                   "farm": "Fazenda Modified", "status": "compliant"})
        )
        r = client.patch("/countries/brazil/batches/LOT-BR-009", json={"farm": "Fazenda Modified"})
        assert r.status_code == 200
        assert r.json()["farm"] == "Fazenda Modified"

    @respx.mock
    def test_delete_relays_204(self, client):
        respx.delete(f"{BRAZIL_URL}/batches/LOT-BR-009").mock(return_value=httpx.Response(204))
        assert client.delete("/countries/brazil/batches/LOT-BR-009").status_code == 204

    @respx.mock
    def test_delete_unknown_batch_stays_404(self, client):
        respx.delete(f"{BRAZIL_URL}/batches/GHOST").mock(
            return_value=httpx.Response(404, json={"detail": "Batch not found"})
        )
        assert client.delete("/countries/brazil/batches/GHOST").status_code == 404


class TestPaginatedMeasures:
    @respx.mock
    def test_pagination_params_relayed(self, client):
        route = respx.get(f"{BRAZIL_URL}/measures").mock(
            return_value=httpx.Response(200, json={"items": [], "total": 0, "limit": 50, "offset": 100})
        )
        r = client.get("/countries/brazil/measures?limit=50&offset=100&warehouse_id=e1")
        assert r.status_code == 200
        params = dict(route.calls[0].request.url.params)
        assert params["limit"] == "50"
        assert params["offset"] == "100"
        assert params["warehouse_id"] == "e1"

    @respx.mock
    def test_empty_filters_not_sent(self, client):
        route = respx.get(f"{BRAZIL_URL}/measures").mock(
            return_value=httpx.Response(200, json={"items": [], "total": 0, "limit": 100, "offset": 0})
        )
        client.get("/countries/brazil/measures")
        params = dict(route.calls[0].request.url.params)
        assert "warehouse_id" not in params
        assert "start" not in params

    def test_limit_capped(self, client):
        assert client.get("/countries/brazil/measures?limit=99999").status_code == 422


class TestParameters:
    @respx.mock
    def test_read_relayed(self, client):
        respx.get(f"{BRAZIL_URL}/parameters/country/brazil").mock(
            return_value=httpx.Response(200, json={"slug": "brazil", "shelf_life_days": 365})
        )
        r = client.get("/countries/brazil/parameters")
        assert r.status_code == 200
        assert r.json()["shelf_life_days"] == 365

    @respx.mock
    def test_update_relayed(self, client):
        route = respx.patch(f"{BRAZIL_URL}/parameters/country/brazil").mock(
            return_value=httpx.Response(200, json={"slug": "brazil", "shelf_life_days": 180})
        )
        r = client.patch("/countries/brazil/parameters", json={"shelf_life_days": 180})
        assert r.status_code == 200
        assert route.called


class TestAlertJournal:
    @respx.mock
    def test_journal_relayed(self, client):
        route = respx.get(f"{BRAZIL_URL}/alerts/journal").mock(
            return_value=httpx.Response(200, json={"items": [], "total": 0, "limit": 100, "offset": 0})
        )
        r = client.get("/countries/brazil/alerts/journal?status=open")
        assert r.status_code == 200
        params = dict(route.calls[0].request.url.params)
        assert params["status"] == "open"
        assert params["country"] == "brazil"

    @respx.mock
    def test_acknowledge_relayed(self, client):
        respx.patch(f"{BRAZIL_URL}/alerts/A1/acknowledge").mock(
            return_value=httpx.Response(200, json={"id": "A1", "acknowledged_by": "noa"})
        )
        r = client.patch("/countries/brazil/alerts/A1/acknowledge", json={"by": "noa"})
        assert r.status_code == 200
        assert r.json()["acknowledged_by"] == "noa"


class TestLatestMeasures:
    @respx.mock
    def test_latest_relayed(self, client):
        respx.get(f"{BRAZIL_URL}/measures/latest").mock(
            return_value=httpx.Response(200, json=[
                {"id": "M1", "warehouse_id": "e1", "temperature": 29.0,
                 "humidity": 55.0, "timestamp": "2026-09-19T08:00:00Z"},
            ])
        )
        r = client.get("/countries/brazil/measures/latest")
        assert r.status_code == 200
        assert len(r.json()) == 1

    @respx.mock
    def test_latest_api_unreachable(self, client):
        respx.get(f"{BRAZIL_URL}/measures/latest").mock(side_effect=httpx.ConnectError("offline"))
        assert client.get("/countries/brazil/measures/latest").status_code == 503
