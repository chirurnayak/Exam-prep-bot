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

MAX_FILE_SIZE_MB = 30
MAX_IMAGE_SIZE_MB = 10
CHUNK_SIZE = 600
CHUNK_OVERLAP = 100
