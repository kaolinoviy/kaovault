from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from agent.config import settings
from agent.db.models import Base
import structlog

log = structlog.get_logger()

# Convert sync URL to async
if not settings.DATABASE_URL:
    raise RuntimeError("DATABASE_URL is not configured. Set it in .env file.")

_url = settings.DATABASE_URL.replace("postgresql://", "postgresql+asyncpg://")

engine = create_async_engine(
    _url,
    pool_size=5,
    max_overflow=10,
    pool_pre_ping=True,  # detect stale connections
    pool_recycle=3600,    # recycle connections every hour
    echo=False,
)

AsyncSessionLocal = sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)


async def init_db():
    # Tables are primarily managed by Alembic (`alembic upgrade head`).
    # Fallback: create missing tables directly if Alembic hasn't run yet.
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        log.info("database.engine_ready", tables=list(Base.metadata.tables.keys()))
    except Exception as e:
        log.error("database.init_failed", error=str(e))
        raise


async def get_session() -> AsyncSession:
    async with AsyncSessionLocal() as session:
        yield session
