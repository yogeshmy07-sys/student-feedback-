import os, secrets

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


class Config:
    DATABASE = os.path.join(BASE_DIR, "database.db")
    # Set SECRET_KEY in the environment to keep logins across restarts
    SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
    SESSION_COOKIE_SAMESITE = "Lax"
