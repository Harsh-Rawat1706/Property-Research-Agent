from langgraph.store.postgres import PostgresStore

from backend.config.settings import get_settings

settings = get_settings()
DATABASE_URL = (
    settings.database_url.get_secret_value()
    if settings.database_url
    else None
)


def get_memory_store():
    if not DATABASE_URL:
        raise ValueError("DATABASE_URL is missing.")
    return PostgresStore.from_conn_string(DATABASE_URL)