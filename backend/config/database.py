
from collections.abc import Generator
from contextlib import contextmanager
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.store.postgres import PostgresStore
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

from backend.config.settings import get_settings

from backend.schemas.preferences import (
    PreferenceExtraction,
    InvestmentPreferences
)

from backend.schemas.research import (
    ResearchPlan,
    ResearchResult,
    EvidenceItem,
)

from backend.schemas.evidence_quality import EvidenceQuality
from backend.schemas.report import ResearchReport
from backend.schemas.locality import (
    LocalityCandidate,
    LocalityDiscoveryResult,
)
from backend.schemas.price_validation import (
    LocalityPriceValidation,
    PriceEvidence,
    PriceValidationReport,
)

settings = get_settings()
DATABASE_URL = (
    settings.database_url.get_secret_value()
    if settings.database_url
    else None
)


def postgres_connection_string() -> str:
    if not DATABASE_URL:
        raise ValueError("DATABASE_URL is missing.")
    if not DATABASE_URL.startswith(("postgres://", "postgresql://")):
        return DATABASE_URL

    parts = urlsplit(DATABASE_URL)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query.setdefault("sslmode", "require")
    query.setdefault("connect_timeout", "15")
    query.setdefault("keepalives", "1")
    query.setdefault("keepalives_idle", "30")
    query.setdefault("keepalives_interval", "10")
    query.setdefault("keepalives_count", "5")
    return urlunsplit((
        parts.scheme,
        parts.netloc,
        parts.path,
        urlencode(query),
        parts.fragment,
    ))


# Explicitly allow only our own application classes
ALLOWED_CHECKPOINT_TYPES = [
    PreferenceExtraction,
    InvestmentPreferences,
    LocalityCandidate,
    LocalityDiscoveryResult,
    ResearchPlan,
    ResearchResult,
    EvidenceItem,
    EvidenceQuality,
    ResearchReport,
    LocalityPriceValidation,
    PriceEvidence,
    PriceValidationReport,
]


@contextmanager
def _checkpointer_context(
    pool, checkpointer
) -> Generator[PostgresSaver, None, None]:
    with pool:
        pool.wait(timeout=30)
        yield checkpointer


@contextmanager
def _store_context(store) -> Generator[PostgresStore, None, None]:
    yield store


def create_database_components():
    if not DATABASE_URL:
        raise ValueError("DATABASE_URL is missing.")

    pool = ConnectionPool(
        postgres_connection_string(),
        min_size=1,
        max_size=4,
        open=False,
        timeout=30,
        max_lifetime=300,
        max_idle=60,
        reconnect_timeout=300,
        check=ConnectionPool.check_connection,
        name="estateiq-langgraph",
        kwargs={
            "autocommit": True,
            "prepare_threshold": 0,
            "row_factory": dict_row,
        },
    )
    checkpointer = PostgresSaver(pool)
    checkpointer.serde = JsonPlusSerializer(
        allowed_msgpack_modules=ALLOWED_CHECKPOINT_TYPES
    )
    store = PostgresStore(conn=pool)

    return (
        _checkpointer_context(pool, checkpointer),
        _store_context(store),
    )
