import os

from dotenv import load_dotenv

load_dotenv()

# Env var names kept in French: they are set on the live k8s deployment, which the
# CI does not re-apply.
COUNTRY_URLS: dict[str, str] = {
    "brazil": os.getenv("BRESIL_API_URL", "http://api_futurekawa:8001"),
    "ecuador": os.getenv("EQUATEUR_API_URL", "http://ecuador-api:8001"),
    "colombia": os.getenv("COLOMBIE_API_URL", "http://colombia-api:8001"),
}
