"""GET /api/config — public, non-secret configuration for the frontend and extension."""
from fastapi import APIRouter

from config import settings
from models.gemini_client import vision_available
from services import whatsapp_service

router = APIRouter(prefix="/api", tags=["config"])


@router.get("/config")
async def public_config():
    """Model names, inference provider and evidence sources actually in use, plus public URLs."""
    sources = ["DuckDuckGo"]
    if settings.GOOGLE_FACT_CHECK_API_KEY:
        sources.insert(0, "Google Fact Check")
    if settings.NEWS_API_KEY:
        sources.insert(0, "NewsAPI")
    gemma = vision_available()
    return {
        "provider": settings.INFERENCE_PROVIDER,
        "models": {"nano": settings.NANO_MODEL, "ultra": settings.ULTRA_MODEL},
        "vision": {"model": settings.GEMMA_MODEL, "provider": "Gemini API"} if gemma else None,
        "evidence_sources": sources,
        "frontend_url": settings.FRONTEND_URL.rstrip("/"),
        "max_claim_chars": settings.MAX_CLAIM_CHARS,
        "repeat_window_days": settings.REPEAT_WINDOW_DAYS,
        # WhatsApp checks are offered only when the server has provider credentials (docs/WHATSAPP_SETUP.md).
        "whatsapp": {"enabled": not whatsapp_service.missing_settings(),
                     "number": (settings.TWILIO_WHATSAPP_FROM if settings.WHATSAPP_PROVIDER == "twilio"
                                else settings.META_DISPLAY_NUMBER) or None,
                     "join_code": (settings.TWILIO_JOIN_CODE or None) if settings.WHATSAPP_PROVIDER == "twilio" else None,
                     "open_to_all": not settings.WHATSAPP_REQUIRE_LINK},
    }
