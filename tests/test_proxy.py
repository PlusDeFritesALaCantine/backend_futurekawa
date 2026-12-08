import pytest
import respx
import httpx
from app import config

BRAZIL_URL = "http://api_futurekawa:8001"

FAKE_BATCHES = [
    {"id": "LOT-BR-001", "country": "brazil", "farm": "Fazenda A",
     "warehouse_id": "e1", "storage_date": "2026-05-19", "status": "compliant"},
]
FAKE_ALERTS = {"problematic_batches": [], "out_of_range_measures": []}


@pytest.fixture(autouse=True)
def patch_country_urls(monkeypatch):
    urls = {"brazil": BRAZIL_URL}
    monkeypatch.setattr(config, "COUNTRY_URLS", urls)
    import app.routers.countries as countries_router
    monkeypatch.setattr(countries_router, "COUNTRY_URLS", urls)
    import app.routers.dashboard as dash_router
    monkeypatch.setattr(dash_router, "COUNTRY_URLS", urls)


@respx.mock
def test_proxy_batches_ok(client):
    route = respx.get(f"{BRAZIL_URL}/batches").mock(return_value=httpx.Response(200, json=FAKE_BATCHES))
    r = client.get("/countries/brazil/batches")
    assert r.status_code == 200
    assert r.json()[0]["id"] == "LOT-BR-001"
    assert route.calls[0].request.url.params["country"] == "brazil"


@respx.mock
def test_proxy_batches_offline(client):
    respx.get(f"{BRAZIL_URL}/batches").mock(side_effect=httpx.ConnectError("offline"))
    assert client.get("/countries/brazil/batches").status_code == 503


@respx.mock
def test_proxy_alerts_ok(client):
    respx.get(f"{BRAZIL_URL}/alerts").mock(return_value=httpx.Response(200, json=FAKE_ALERTS))
    r = client.get("/countries/brazil/alerts")
    assert r.status_code == 200
    assert "problematic_batches" in r.json()


@respx.mock
def test_proxy_alerts_offline(client):
    respx.get(f"{BRAZIL_URL}/alerts").mock(side_effect=httpx.ConnectError("offline"))
    assert client.get("/countries/brazil/alerts").status_code == 503


def test_proxy_unknown_country(client):
    assert client.get("/countries/germany/batches").status_code == 404


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
