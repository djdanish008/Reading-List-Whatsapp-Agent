import os
import sys
import tempfile

# Settings must exist before the app modules are imported.
os.environ.setdefault("DB_PATH", os.path.join(tempfile.mkdtemp(), "test.db"))
os.environ.setdefault("ADMIN_PHONE", "919999999999")
os.environ.setdefault("BASE_URL", "https://bot.test")
os.environ.setdefault("GOOGLE_CLIENT_JSON", "{}")
os.environ.setdefault("WA_VERIFY_TOKEN", "verify-me")
os.environ.setdefault("WA_ACCESS_TOKEN", "dummy")
os.environ.setdefault("WA_PHONE_NUMBER_ID", "1")
os.environ.setdefault("WA_APP_SECRET", "test-app-secret")
os.environ.setdefault("ANTHROPIC_API_KEY", "dummy")
from cryptography.fernet import Fernet
os.environ.setdefault("FERNET_KEY", Fernet.generate_key().decode())   # a throwaway key for each test run

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
