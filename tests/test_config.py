from app.config import Settings


def test_render_postgres_url_uses_psycopg_driver():
    settings = Settings(database_url="postgresql://vera:secret@db.example.com/vera")

    assert settings.database_url == "postgresql+psycopg://vera:secret@db.example.com/vera"


def test_legacy_postgres_url_uses_psycopg_driver():
    settings = Settings(database_url="postgres://vera:secret@db.example.com/vera")

    assert settings.database_url == "postgresql+psycopg://vera:secret@db.example.com/vera"
