import os
from dotenv import load_dotenv

basedir = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(basedir, ".env"))


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY") or "dev-only-change-me"

    # No silent PostgreSQL fallback. If .env is missing or DATABASE_URL
    # isn't set, defaulting to a Postgres URL produces a confusing
    # "No module named 'psycopg2'" traceback thirty frames deep instead
    # of telling you the real problem. Fail with a readable message.
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL")
    if not SQLALCHEMY_DATABASE_URI:
        raise RuntimeError(
            "DATABASE_URL is not set.\n"
            f"Expected a .env file at: {os.path.join(basedir, '.env')}\n"
            "It must contain a line such as:\n"
            "    DATABASE_URL=sqlite:///solarease.db\n"
            "Copy .env.example to .env and fill in your values.\n"
            "Note: the file must be named exactly '.env' — not '.env.local'."
        )

    # psycopg 3 needs the +psycopg suffix; plain postgresql:// makes
    # SQLAlchemy look for psycopg2. Rewrite it rather than fail.
    if SQLALCHEMY_DATABASE_URI.startswith("postgresql://"):
        try:
            import psycopg2  # noqa: F401
        except ImportError:
            try:
                import psycopg  # noqa: F401
                SQLALCHEMY_DATABASE_URI = SQLALCHEMY_DATABASE_URI.replace(
                    "postgresql://", "postgresql+psycopg://", 1
                )
            except ImportError:
                raise RuntimeError(
                    "DATABASE_URL points at PostgreSQL but no driver is installed.\n"
                    "Install one:  pip install \"psycopg[binary]\"\n"
                    "Or use SQLite instead:  DATABASE_URL=sqlite:///solarease.db"
                )

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    UPLOAD_FOLDER = os.path.join(basedir, "uploads")
    MAX_CONTENT_LENGTH = 8 * 1024 * 1024  # 8 MB

    # Solar calculation defaults (tunable by admin later)
    DEFAULT_PEAK_SUN_HOURS = 5.0
    DEFAULT_LOSS_FACTOR = 1.20
    DEFAULT_PANEL_WATTS = 550
    DEFAULT_BATTERY_VOLTAGE = 48
    DEFAULT_DEPTH_OF_DISCHARGE = 0.80
    DEFAULT_BATTERY_EFFICIENCY = 0.90


class DevelopmentConfig(Config):
    DEBUG = True


class TestingConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "TEST_DATABASE_URL", "sqlite:///:memory:"
    )


class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = True


config_map = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
    "default": DevelopmentConfig,
}
