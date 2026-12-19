"""Scam template semantic retrieval for Shield (RAG v1).

Additive signal: queries kb_documents for source_type='scam_template' using
pure in-memory NumPy cosine similarity over local embeddings.
Never replaces rule-based detectors; provides additional evidence to the verdict.
"""
from __future__ import annotations

import asyncio
import concurrent.futures
from typing import TYPE_CHECKING

from config import settings
from shield.kb.retrieve import retrieve
from shield.schemas import ScamTemplateEvidence

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


async def a_retrieve_scam_template(
    text: str,
    session: AsyncSession | None = None,
    session_factory=None,
    threshold: float | None = None,
) -> ScamTemplateEvidence | None:
    """Retrieve the closest matching scam template above the threshold."""
    if not text or not text.strip():
        return None

    thresh = settings.KB_SIMILARITY_THRESHOLD if threshold is None else threshold

    try:
        if session is not None:
            hits = await retrieve(text, session, threshold=thresh, k=1, source_type="scam_template")
        elif session_factory is not None:
            async with session_factory() as sess:
                hits = await retrieve(text, sess, threshold=thresh, k=1, source_type="scam_template")
        else:
            from database import connection
            if connection.SessionLocal is None:
                await connection.init_db()
            async with connection.session_factory()() as sess:
                hits = await retrieve(text, sess, threshold=thresh, k=1, source_type="scam_template")
    except Exception:
        # DB unavailable or retrieval failure; fail soft
        return None

    if not hits:
        return None

    top = hits[0]
    return ScamTemplateEvidence(
        template_id=top.id,
        template_name=top.title,
        score=round(top.score, 4),
        excerpt=top.excerpt,
    )


def retrieve_scam_template(
    text: str,
    session: AsyncSession | None = None,
    session_factory=None,
    threshold: float | None = None,
) -> ScamTemplateEvidence | None:
    """Synchronous wrapper for scan pipeline contexts."""
    if not text or not text.strip():
        return None

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    def run_isolated():
        return asyncio.run(_on_own_engine(text, session, session_factory, threshold))

    try:
        if loop and loop.is_running():
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                return pool.submit(run_isolated).result()
        return run_isolated()
    except Exception:
        return None


async def _on_own_engine(text, session, session_factory, threshold):
    """Run the lookup on this event loop with its own short-lived engine.

    The app's pooled engine belongs to the server's main loop. Borrowing its connections from another loop
    (asyncio.run in a worker thread) corrupts the asyncpg pool and, on Postgres, crashed the API process.
    """
    if session is not None or session_factory is not None:
        return await a_retrieve_scam_template(text, session=session, session_factory=session_factory, threshold=threshold)
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from database import connection

    url = connection.active_url or settings.ASYNC_DATABASE_URL
    engine = connection._make_engine(url, True)  # NullPool: nothing outlives this loop
    try:
        factory = async_sessionmaker(engine, expire_on_commit=False)
        return await a_retrieve_scam_template(text, session_factory=factory, threshold=threshold)
    finally:
        await engine.dispose()
