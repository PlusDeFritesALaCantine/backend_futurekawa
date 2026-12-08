import asyncio

from fastapi import APIRouter

from app.config import COUNTRY_URLS
from app.services.aggregator import fetch_country_summary

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard")
async def dashboard():
    tasks = [fetch_country_summary(country, url) for country, url in COUNTRY_URLS.items()]
    results = await asyncio.gather(*tasks)
    return {"countries": list(results)}
