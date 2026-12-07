"""
Database Session and Async Engine Configuration
================================================
Configures SQLAlchemy 2.0 async engine and sessionmaker.
Supports both PostgreSQL (+asyncpg) and SQLite (+aiosqlite) with automatic local fallback.
"""

import logging
from typing import AsyncGenerator
from contextlib import asynccontextmanager
from sqlalchemy.pool import NullPool
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from app.core.config import settings
from app.db.base import Base

logger = logging.getLogger(__name__)


def create_engine_for_url(url: str):
    kwargs = {"echo": False, "future": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        kwargs["poolclass"] = NullPool
    return create_async_engine(url, **kwargs)


# Active engine & sessionmaker (re-bound if fallback triggers)
_active_db_url = settings.async_database_url
_db_initialized = False
async_engine = create_engine_for_url(_active_db_url)
AsyncSessionLocal = async_sessionmaker(
    bind=async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def ensure_db_initialized() -> None:
    """Lazily initializes the database schema if init_db() has not yet run."""
    global _db_initialized
    if not _db_initialized:
        await init_db()


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency that provides an asynchronous database session per request.
    Rolls back uncommitted transactions on exception and automatically closes.
    """
    await ensure_db_initialized()
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


@asynccontextmanager
async def get_db_context() -> AsyncGenerator[AsyncSession, None]:
    """
    Async context manager for non-HTTP background tasks, MCP servers, and agent nodes.
    Usage:
        async with get_db_context() as session:
            ...
    """
    await ensure_db_initialized()
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()



async def init_db() -> None:
    """
    Initializes database tables on application startup.
    Attempts connection to the configured database. If PostgreSQL is configured
    but unreachable (e.g. local service not started), gracefully falls back
    to local SQLite storage so the platform remains fully functional.
    """
    global async_engine, AsyncSessionLocal, _active_db_url, _db_initialized

    # Import all models to ensure complete metadata registration
    import app.models  # noqa: F401

    try:
        async with async_engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        _db_initialized = True
        logger.info(f"Database successfully connected and initialized: {_active_db_url}")
    except (ConnectionError, OSError, Exception) as e:
        if not _active_db_url.startswith("sqlite"):
            fallback_path = settings.STORAGE_DIR / "career_agent.db"
            fallback_url = f"sqlite+aiosqlite:///{fallback_path.as_posix()}"
            logger.warning(
                f"Configured database ({_active_db_url}) failed connection: {e}. "
                f"Gracefully falling back to local SQLite: {fallback_url}"
            )
            try:
                await async_engine.dispose()
            except Exception:
                pass

            _active_db_url = fallback_url
            async_engine = create_engine_for_url(fallback_url)
            AsyncSessionLocal = async_sessionmaker(
                bind=async_engine,
                class_=AsyncSession,
                expire_on_commit=False,
                autoflush=False,
            )
            async with async_engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            _db_initialized = True
            logger.info("Local SQLite database initialized with all tables.")
        else:
            raise


async def close_db() -> None:
    """Disposes engine connection pool on application shutdown."""
    await async_engine.dispose()
