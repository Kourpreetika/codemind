import logging
import re

from fastapi import APIRouter, Depends, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.constants import APP_VERSION, EXPECTED_TABLES, PHASE
from app.database.session import get_session
from app.schemas.health import DatabaseHealth, HealthCheck, HealthResponse

router = APIRouter()
logger = logging.getLogger(__name__)

_VECTOR_TYPE = re.compile(r"vector\((\d+)\)")


def parse_vector_dimensions(type_name: str | None) -> int | None:
    if not type_name:
        return None
    match = _VECTOR_TYPE.search(type_name)
    if match is None:
        return None
    return int(match.group(1))


def _unavailable_health() -> HealthResponse:
    skipped = "Skipped because the database is unreachable."
    tables = {name: False for name in EXPECTED_TABLES}
    checks = [
        HealthCheck(name="database", ok=False, detail="Database check failed."),
        HealthCheck(name="pgvector", ok=False, detail=skipped),
        HealthCheck(name="schema", ok=False, detail=skipped),
        HealthCheck(name="embedding_dimensions", ok=False, detail=skipped),
    ]
    return HealthResponse(
        status="degraded",
        service="codemind-ai",
        version=APP_VERSION,
        phase=PHASE,
        checks=checks,
        database=DatabaseHealth(
            connected=False,
            pgvector=False,
            embedding_dimensions_match=False,
            tables=tables,
        ),
    )


async def build_health(session: AsyncSession, settings: Settings) -> HealthResponse:
    try:
        postgres_version = (await session.execute(text("SELECT version()"))).scalar_one()
        pgvector_version = (
            await session.execute(
                text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
            )
        ).scalar_one_or_none()
        table_rows = (
            await session.execute(
                text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            )
        ).scalars().all()
        vector_row = (
            await session.execute(
                text(
                    """
                    SELECT format_type(a.atttypid, a.atttypmod) AS formatted,
                           a.atttypmod AS typmod
                    FROM pg_attribute a
                    JOIN pg_class c ON c.oid = a.attrelid
                    JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE n.nspname = 'public'
                      AND c.relname = 'code_chunks'
                      AND a.attname = 'embedding'
                      AND NOT a.attisdropped
                    """
                )
            )
        ).one_or_none()
    except Exception:
        logger.exception("Database health check failed")
        return _unavailable_health()

    present = set(table_rows)
    tables = {name: name in present for name in EXPECTED_TABLES}
    missing = [name for name, ok in tables.items() if not ok]

    formatted = vector_row.formatted if vector_row is not None else None
    typmod = vector_row.typmod if vector_row is not None else None
    dimensions = parse_vector_dimensions(formatted)
    if dimensions is None and isinstance(typmod, int) and typmod > 0:
        dimensions = typmod

    pgvector_ok = pgvector_version is not None
    schema_ok = not missing
    dimensions_ok = dimensions == settings.embedding_dimensions
    postgres_short = postgres_version.split(" (", 1)[0]

    checks = [
        HealthCheck(name="database", ok=True, detail=postgres_short),
        HealthCheck(
            name="pgvector",
            ok=pgvector_ok,
            detail=(
                f"Extension version {pgvector_version}"
                if pgvector_ok
                else "The vector extension is not installed."
            ),
        ),
        HealthCheck(
            name="schema",
            ok=schema_ok,
            detail=(
                "All application tables are present."
                if schema_ok
                else f"Missing tables: {', '.join(missing)}."
            ),
        ),
        HealthCheck(
            name="embedding_dimensions",
            ok=dimensions_ok,
            detail=(
                f"Column vector({dimensions}) matches the configured model."
                if dimensions_ok
                else (
                    f"Column dimension is {dimensions}; "
                    f"configuration expects {settings.embedding_dimensions}."
                )
            ),
        ),
    ]
    status = "ok" if all(check.ok for check in checks) else "degraded"
    return HealthResponse(
        status=status,
        service="codemind-ai",
        version=APP_VERSION,
        phase=PHASE,
        checks=checks,
        database=DatabaseHealth(
            connected=True,
            postgres_version=postgres_version,
            pgvector=pgvector_ok,
            pgvector_version=pgvector_version,
            embedding_dimensions=dimensions,
            embedding_dimensions_match=dimensions_ok,
            tables=tables,
        ),
    )


@router.get("/health", response_model=HealthResponse)
async def health(
    response: Response,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    payload = await build_health(session, settings)
    if payload.status != "ok":
        response.status_code = 503
    return payload
