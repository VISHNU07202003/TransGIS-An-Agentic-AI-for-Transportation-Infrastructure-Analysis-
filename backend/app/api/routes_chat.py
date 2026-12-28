import logging
import time
from threading import BoundedSemaphore

from fastapi import APIRouter, HTTPException, Request
from app.schemas import ChatRequest, ChatResponse
from app.agents.agent import TransportationAgent
from app.config import get_settings
from app.db import check_database_connection
from app.operational import get_store
from app.security import authenticate, configured_tokens, ROLES
from app.services import snowflake_snapshot as snapshot

router = APIRouter(prefix="/api")
logger = logging.getLogger(__name__)
# Global process-level concurrency backpressure. Durable global counters below
# enforce the credit-bearing request budgets even across workers.
_snapshot_slot = BoundedSemaphore(1)


def _snapshot_ready(settings):
    if not (settings.snowflake_snapshot_enabled
            and bool(settings.snowflake_snapshot_profile.strip())
            and settings.auth_mode == "required"):
        return False
    try:
        return any(ROLES[token["role"]] >= ROLES["analyst"] for token in configured_tokens())
    except (TypeError, ValueError, KeyError):
        return False


@router.get("/chat/providers")
def providers():
    settings = get_settings()
    return {
        "default": "legacy",
        "snowflake_snapshot": {
            "enabled": _snapshot_ready(settings),
            "auth_required": True,
            "snapshot_id": snapshot.SNAPSHOT_ID,
            "max_question_length": snapshot.MAX_QUESTION,
            "limitations": snapshot.LIMITATIONS,
        },
    }


def _reserve_budget(settings):
    now = int(time.time())
    for window, limit in ((86400, settings.snowflake_snapshot_per_day),
                          (60, settings.snowflake_snapshot_per_minute)):
        epoch = now // window
        count = get_store().increment(f"snowflake-snapshot:{window}:{epoch}", (epoch + 1) * window)
        if count > limit:
            raise HTTPException(429, "Snapshot request budget reached. Try later.",
                                headers={"Retry-After": str((epoch + 1) * window - now)})


def _snapshot_chat(request: ChatRequest, http_request: Request):
    settings = get_settings()
    if not _snapshot_ready(settings):
        return snapshot.unavailable(request, "PROVIDER_DISABLED",
                                    "Snowflake snapshot provider is not enabled on this server. Choose the original GIS provider.", error=True)
    principal = authenticate(http_request)
    if ROLES[principal.role] < ROLES["analyst"]:
        raise HTTPException(403, "Snapshot analysis requires an analyst access token.")
    if request.location is not None or request.selected_intersection_id is not None:
        return snapshot.unavailable(request, "UNSUPPORTED_MAP_CONTEXT",
                                    "Snapshot records are separate from map intersections. Ask for an explicit FDOT object, Gainesville station or exact Gainesville block.")
    try:
        intent = snapshot.parse_intent(request.message)
    except snapshot.UnsupportedQuestion as exc:
        return snapshot.unavailable(request, "UNSUPPORTED_REQUEST", str(exc))
    except Exception:
        logger.warning("snapshot_metadata_unavailable")
        return snapshot.unavailable(request, "METADATA_UNAVAILABLE", "Snapshot metadata is not available; no cloud call was made.", error=True)
    if not _snapshot_slot.acquire(blocking=False):
        raise HTTPException(429, "Snapshot provider is busy. Try later.", headers={"Retry-After": "10"})
    try:
        _reserve_budget(settings)
        result = snapshot.execute_snapshot(request.message, intent, settings.snowflake_snapshot_profile,
                                           settings.snowflake_snapshot_statement_timeout)
        return snapshot.to_response(request, intent, result)
    except HTTPException:
        raise
    except Exception:
        # Do not leak connector error text, secrets, raw model or account metadata.
        # No automatic retry and no silent fallback to the legacy provider.
        logger.warning("snapshot_provider_unavailable")
        return snapshot.unavailable(request, "PROVIDER_UNAVAILABLE",
                                    "Snowflake snapshot service is temporarily unavailable. No alternate result was substituted.", error=True)
    finally:
        _snapshot_slot.release()


@router.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest, http_request: Request):
    """Chat endpoint for asking natural language transportation questions."""
    if request.provider == "snowflake_snapshot":
        return _snapshot_chat(request, http_request)

    db = None
    if check_database_connection():
        from app.db import SessionLocal
        try:
            db = SessionLocal()
        except Exception:
            db = None

    try:
        agent = TransportationAgent()
        response = agent.process_query(request, db)
        return response
    finally:
        if db:
            db.close()
