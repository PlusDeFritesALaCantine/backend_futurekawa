import asyncio

from fastapi import APIRouter

from app.config import COUNTRY_URLS
from app.services.aggregator import fetch_country_summary

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard")
async def dashboard():
    tasks = [fetch_country_summary(country_id, url) for country_id, url in COUNTRY_URLS.items()]
    return {"countries": list(await asyncio.gather(*tasks))}
