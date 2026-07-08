from dotenv import load_dotenv
import os

load_dotenv()

# Telegram
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")

# Elasticsearch
ES_URL   = os.getenv("ES_URL", "https://localhost:9200")
ES_USER  = os.getenv("ES_USER", "elastic")
ES_PASS  = os.getenv("ES_PASS")
ES_INDEX = os.getenv("ES_INDEX", "parts_normalized")

# Phaeton API
PHAETON_URL  = os.getenv("PHAETON_URL", "http://api.phaeton.kz/api/Search")
PHAETON_GUID = os.getenv("PHAETON_GUID")
PHAETON_KEY  = os.getenv("PHAETON_KEY")

# опенай
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL   = os.getenv("OPENAI_MODEL", "gpt-4o-mini")