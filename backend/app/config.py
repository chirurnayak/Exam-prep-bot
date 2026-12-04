import os
from pathlib import Path
from dotenv import load_dotenv

# Prevent Hugging Face and Chroma from making slow external network telemetry calls
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["ANONYMIZED_TELEMETRY"] = "False"
os.environ["TOKENIZERS_PARALLELISM"] = "false"

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = Path(os.getenv("DATA_DIR", str(BASE_DIR))).expanduser().resolve()
UPLOADS_DIR = DATA_DIR / "uploads"
CHROMADB_DIR = DATA_DIR / "chromadb_data"
DB_PATH = DATA_DIR / "exammate.db"

# Ensure runtime directories exist
DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
CHROMADB_DIR.mkdir(parents=True, exist_ok=True)

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
GEMINI_TIMEOUT_SECONDS = 90
EMBEDDING_MODEL_NAME = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
GCS_BUCKET = os.getenv("GCS_BUCKET", "").strip()
APP_ENV = os.getenv("APP_ENV", "development").strip().casefold()
DEV_AI_TEST_MODE = os.getenv("DEV_AI_TEST_MODE", "false").strip().casefold() == "true"
if DEV_AI_TEST_MODE and APP_ENV != "development":
    raise RuntimeError("DEV_AI_TEST_MODE can only be enabled when APP_ENV=development.")
SESSION_COOKIE_NAME = "exammate_session"
SESSION_TTL_SECONDS = 7 * 24 * 60 * 60
SESSION_BROWSER_TTL_SECONDS = 12 * 60 * 60
SECURE_COOKIES = APP_ENV == "production"
SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USERNAME = os.getenv("SMTP_USERNAME", "").strip()
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM_EMAIL = os.getenv("SMTP_FROM_EMAIL", "").strip()
FRONTEND_URL = os.getenv(
    "FRONTEND_URL",
    os.getenv("FRONTEND_ORIGINS", "http://localhost:5173").split(",")[0],
).strip().rstrip("/")
GEMINI_DAILY_LIMIT_PER_USER = int(os.getenv("GEMINI_DAILY_LIMIT_PER_USER", "20"))
GEMINI_DAILY_LIMIT_GLOBAL = int(os.getenv("GEMINI_DAILY_LIMIT_GLOBAL", "100"))

MAX_FILE_SIZE_MB = 30
MAX_IMAGE_SIZE_MB = 10
CHUNK_SIZE = 1000
CHUNK_OVERLAP = 150
