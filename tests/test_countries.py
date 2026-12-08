"""Relay of the front-end calls to the country APIs (country identified by id)."""
import json

import httpx
import pytest
import respx

from app import config

BRAZIL = "http://brazil-api:8001"
ECUADOR = "http://ecuador-api:8001"

BATCH = {"id": 1, "storage_date": "2026-07-23T00:00:00Z", "status": "ok", "warehouse_id": 1, "farm_id": 1,
         "warehouse": {"id": 1, "address": None, "country_id": 1},
         "farm": {"id": 1, "name": "Fazenda", "location": "Brazil", "country_id": 1}}
MEASUREMENT = {"id": 7, "temperature": 29.5, "humidity": 54.1, "timestamp": "2026-09-18T10:00:00Z",
               "sensor_id": 1, "batch_id": 1}


@pytest.fixture(autouse=True)
def urls(monkeypatch):
    mapping = {1: BRAZIL, 2: ECUADOR}
    monkeypatch.setattr(config, "COUNTRY_URLS", mapping)
    import app.routers.countries as countries
    import app.routers.dashboard as dashboard
    monkeypatch.setattr(countries, "COUNTRY_URLS", mapping)
    monkeypatch.setattr(dashboard, "COUNTRY_URLS", mapping)


def _params(route):
    return dict(route.calls[0].request.url.params)


# --- Dashboard ----------------------------------------------------------------

@respx.mock
def test_dashboard_one_country_up_one_down(client):
    respx.get(f"{BRAZIL}/countries/1").mock(return_value=httpx.Response(200, json={"id": 1, "name": "Brazil"}))
    respx.get(f"{BRAZIL}/batches").mock(return_value=httpx.Response(200, json=[BATCH]))
    respx.get(f"{BRAZIL}/alerts").mock(return_value=httpx.Response(200, json={
        "problematic_batches": [{"batch": BATCH, "reason": "x"}], "out_of_range_measurements": []}))
    respx.get(f"{BRAZIL}/measurements/latest").mock(return_value=httpx.Response(200, json=[MEASUREMENT]))
    respx.route(host="ecuador-api").mock(side_effect=httpx.ConnectError("offline"))

    countries = {c["id"]: c for c in client.get("/dashboard").json()["countries"]}
    assert countries[1] == {"id": 1, "name": "Brazil", "status": "ok", "batch_count": 1,
                            "alert_count": 1, "latest_measurement": MEASUREMENT}
    assert countries[2]["status"] == "unavailable"
    assert countries[2]["batch_count"] is None


# --- Relay ----------------------------------------------------------------------

@respx.mock
def test_batches_filtered_by_country(client):
    route = respx.get(f"{BRAZIL}/batches").mock(return_value=httpx.Response(200, json=[BATCH]))
    r = client.get("/countries/1/batches")
    assert r.status_code == 200 and r.json()[0]["farm"]["name"] == "Fazenda"
    assert _params(route) == {"country_id": "1"}


@respx.mock
def test_create_batch_relays_body_and_keeps_api_errors(client):
    body = {"storage_date": "2026-12-01T00:00:00Z", "warehouse_id": 1, "farm_id": 1}
    route = respx.post(f"{BRAZIL}/batches").mock(return_value=httpx.Response(201, json=BATCH))
    assert client.post("/countries/1/batches", json=body).status_code == 201
    assert json.loads(route.calls[0].request.content) == body

    respx.post(f"{BRAZIL}/batches").mock(return_value=httpx.Response(422, json={"detail": "Unknown farm"}))
    r = client.post("/countries/1/batches", json=body)
    assert r.status_code == 422 and r.json()["detail"] == "Unknown farm"


@respx.mock
def test_update_and_delete_batch(client):
    respx.patch(f"{BRAZIL}/batches/1").mock(return_value=httpx.Response(200, json=BATCH))
    respx.delete(f"{BRAZIL}/batches/1").mock(return_value=httpx.Response(204))
    respx.delete(f"{BRAZIL}/batches/9").mock(return_value=httpx.Response(404, json={"detail": "Batch not found"}))
    assert client.patch("/countries/1/batches/1", json={"farm_id": 1}).status_code == 200
    assert client.delete("/countries/1/batches/1").status_code == 204
    assert client.delete("/countries/1/batches/9").status_code == 404


@respx.mock
def test_measurements_pagination_and_filters(client):
    route = respx.get(f"{BRAZIL}/measurements").mock(
        return_value=httpx.Response(200, json={"items": [], "total": 0, "limit": 50, "offset": 100}))
    client.get("/countries/1/measurements?limit=50&offset=100&warehouse_id=1")
    assert _params(route) == {"country_id": "1", "warehouse_id": "1", "limit": "50", "offset": "100"}
    assert client.get("/countries/1/measurements?limit=99999").status_code == 422


@respx.mock
def test_latest_measurements_are_filtered_by_country(client):
    route = respx.get(f"{BRAZIL}/measurements/latest").mock(return_value=httpx.Response(200, json=[MEASUREMENT]))
    assert client.get("/countries/1/measurements/latest").json() == [MEASUREMENT]
    assert _params(route) == {"country_id": "1"}


@respx.mock
def test_alerts_journal_and_end(client):
    journal = respx.get(f"{BRAZIL}/alerts/journal").mock(
        return_value=httpx.Response(200, json={"items": [], "total": 0, "limit": 100, "offset": 0}))
    end = respx.patch(f"{BRAZIL}/alerts/5/end").mock(
        return_value=httpx.Response(200, json={"id": 5, "ended_by": "noa"}))
    client.get("/countries/1/alerts/journal?status=open")
    assert _params(journal) == {"country_id": "1", "status": "open", "limit": "100", "offset": "0"}
    assert client.patch("/countries/1/alerts/5/end", json={"by": "noa"}).json()["ended_by"] == "noa"
    assert json.loads(end.calls[0].request.content) == {"by": "noa"}


@respx.mock
def test_parameters_and_reference_lists(client):
    respx.get(f"{BRAZIL}/countries/1").mock(return_value=httpx.Response(200, json={"id": 1, "name": "Brazil"}))
    patch = respx.patch(f"{BRAZIL}/countries/1").mock(return_value=httpx.Response(200, json={"id": 1}))
    farms = respx.get(f"{BRAZIL}/farms").mock(return_value=httpx.Response(200, json=[]))
    respx.get(f"{BRAZIL}/warehouses").mock(return_value=httpx.Response(200, json=[{"id": 1}]))
    assert client.get("/countries/1/parameters").json()["name"] == "Brazil"
    assert client.patch("/countries/1/parameters", json={"temperature_threshold": 4}).status_code == 200
    assert json.loads(patch.calls[0].request.content) == {"temperature_threshold": 4}
    assert client.get("/countries/1/farms").status_code == 200 and _params(farms) == {"country_id": "1"}
    assert client.get("/countries/1/warehouses").json() == [{"id": 1}]


@respx.mock
def test_unreachable_and_unknown_country(client):
    respx.get(f"{BRAZIL}/batches").mock(side_effect=httpx.ConnectError("offline"))
    assert client.get("/countries/1/batches").status_code == 503
    assert client.get("/countries/99/batches").status_code == 404
    assert client.get("/countries/brazil/batches").status_code == 422


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


@respx.mock
def test_country_list_reads_names_from_the_apis(client):
    respx.get(f"{BRAZIL}/countries/1").mock(return_value=httpx.Response(200, json={"id": 1, "name": "Brasil"}))
    respx.get(f"{ECUADOR}/countries/2").mock(side_effect=httpx.ConnectError("offline"))
    assert client.get("/countries").json() == [
        {"id": 1, "name": "Brasil", "url": BRAZIL},
        {"id": 2, "name": None, "url": ECUADOR},
    ]
