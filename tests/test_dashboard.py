import pytest
import respx
import httpx
from app import config

BRAZIL_URL = "http://api_futurekawa:8001"
ECUADOR_URL = "http://ecuador-api:8001"

FAKE_BATCHES = [{"id": "L1", "country": "brazil", "farm": "X",
                 "warehouse_id": "e1", "storage_date": "2026-05-19", "status": "compliant"}]
FAKE_ALERTS = {"problematic_batches": [{"batch": FAKE_BATCHES[0], "reason": "test"}],
               "out_of_range_measures": []}
FAKE_LATEST = [{"id": "M1", "warehouse_id": "e1", "temperature": 29.5,
                "humidity": 54.1, "timestamp": "2026-05-29T10:00:00Z"}]


@pytest.fixture(autouse=True)
def patch_country_urls(monkeypatch):
    urls = {"brazil": BRAZIL_URL, "ecuador": ECUADOR_URL}
    monkeypatch.setattr(config, "COUNTRY_URLS", urls)
    import app.routers.dashboard as dash
    monkeypatch.setattr(dash, "COUNTRY_URLS", urls)


def _offline(url):
    for path in ("batches", "alerts", "measures/latest"):
        respx.get(f"{url}/{path}").mock(side_effect=httpx.ConnectError("offline"))


@respx.mock
def test_dashboard_brazil_ok_ecuador_offline(client):
    respx.get(f"{BRAZIL_URL}/batches").mock(return_value=httpx.Response(200, json=FAKE_BATCHES))
    respx.get(f"{BRAZIL_URL}/alerts").mock(return_value=httpx.Response(200, json=FAKE_ALERTS))
    respx.get(f"{BRAZIL_URL}/measures/latest").mock(return_value=httpx.Response(200, json=FAKE_LATEST))
    _offline(ECUADOR_URL)

    r = client.get("/dashboard")
    assert r.status_code == 200
    countries = {c["name"]: c for c in r.json()["countries"]}

    assert countries["brazil"]["status"] == "ok"
    assert countries["brazil"]["batch_count"] == 1
    assert countries["brazil"]["alert_count"] == 1
    assert countries["brazil"]["latest_measure"]["temperature"] == 29.5

    assert countries["ecuador"]["status"] == "unavailable"
    assert countries["ecuador"]["batch_count"] is None
    assert countries["ecuador"]["latest_measure"] is None


@respx.mock
def test_dashboard_all_offline(client):
    _offline(BRAZIL_URL)
    _offline(ECUADOR_URL)

    r = client.get("/dashboard")
    assert r.status_code == 200
    for country in r.json()["countries"]:
        assert country["status"] == "unavailable"


@respx.mock
def test_dashboard_without_alerts(client):
    no_alerts = {"problematic_batches": [], "out_of_range_measures": []}
    respx.get(f"{BRAZIL_URL}/batches").mock(return_value=httpx.Response(200, json=FAKE_BATCHES))
    respx.get(f"{BRAZIL_URL}/alerts").mock(return_value=httpx.Response(200, json=no_alerts))
    respx.get(f"{BRAZIL_URL}/measures/latest").mock(return_value=httpx.Response(200, json=[]))
    _offline(ECUADOR_URL)

    r = client.get("/dashboard")
    brazil = next(c for c in r.json()["countries"] if c["name"] == "brazil")
    assert brazil["alert_count"] == 0
    assert brazil["latest_measure"] is None
