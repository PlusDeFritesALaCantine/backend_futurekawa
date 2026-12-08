import os

from dotenv import load_dotenv

load_dotenv()

# Country id (country.id in the database) -> URL of that country's API.
# Env var names kept: they are set on the live k8s deployment, which the CI does not re-apply.
COUNTRY_URLS: dict[int, str] = {
    1: os.getenv("BRESIL_API_URL", "http://api_futurekawa:8001"),
    2: os.getenv("EQUATEUR_API_URL", "http://ecuador-api:8001"),
    3: os.getenv("COLOMBIE_API_URL", "http://colombia-api:8001"),
}
