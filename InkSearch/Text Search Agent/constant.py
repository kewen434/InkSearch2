import os
from dotenv import load_dotenv

load_dotenv()

SEARCH_BASE_URL = "https://g2.ltfc.net"
SEARCH_API_BASE = "https://api.quanku.art"

API_APP_KEY = os.getenv("LTFC_APP_KEY", "CAGWEB")
API_APP_SEC = os.getenv("LTFC_APP_SEC", "ZETYK0B8KTQB41KYWA2")

COMPLETION_MODEL = os.getenv("COMPLETION_MODEL", "gpt-4o-2024-08-06")
LOG_PATH = os.getenv("TEXT_SEARCH_LOG_PATH", None)

DEFAULT_SEARCH_TYPE = "SOURCE"
DEFAULT_PAGE_TIMEOUT = 30000
DEFAULT_SEARCH_TIMEOUT = 10000
