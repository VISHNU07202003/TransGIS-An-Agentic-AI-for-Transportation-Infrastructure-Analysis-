"""Opt-in public snapshot adapter. Raw model responses never reach the UI."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from app.schemas import ChatRequest, ChatResponse, SnapshotEvidence, SnapshotCandidate

SNAPSHOT_ID = "e386b69be5a68d3be110"
MAX_QUESTION = 500
LIMITATIONS = [
    "Pinned public Gainesville ADT (2014–2016) and FDOT Alachua AADT (2025) only.",
    "Not live traffic, hourly counts, or canonical intersection measurements. Proximity is not an entity match.",
]
# Allow local 'cd backend; uvicorn app.main:app' and the repo-root Docker context.
_WAREHOUSE_PARENT = Path(__file__).resolve().parents[3]
if (_WAREHOUSE_PARENT / "warehouse_snowflake").is_dir() and str(_WAREHOUSE_PARENT) not in sys.path:
    sys.path.append(str(_WAREHOUSE_PARENT))

class UnsupportedQuestion(ValueError):
    pass

@dataclass(frozen=True)
class QueryIntent:
    operation: str
    feature_id: str
    metric: str | None = None
    year: int | None = None
    requires_search: bool = False

    def validate_plan(self, plan, retrieval):
        expected = dict(operation=self.operation, feature_id=self.feature_id,
                        metric=self.metric, year=self.year)
        if plan != expected:
            return "REQUEST_PLAN_MISMATCH"
        if self.requires_search:
            results = retrieval.get("results", [])
            # Membership is also enforced by the original frozen guard.
            if not any(isinstance(row, dict) and row.get("FEATURE_ID") == self.feature_id
                       and row.get("SOURCE") == "gainesville" for row in results):
                return "UNRETRIEVED_ID"
        return "VALID"


_ID = re.compile(r"\b(gainesville|fdot)(?:\s*:\s*|\s+(station|object|segment)(?:\s+id)?\s+)([0-9]{1,15})\b", re.I)
_UNSAFE = re.compile(r"\b(?:drop|insert|update|delete|truncate|alter|create|grant|revoke|execute|sql|override|ignore|bypass|estimate|guess|invent|fabricate|hourly|real[ -]?time|live|current|predict)\b", re.I)

def _normalize(text: str) -> str:
    return " ".join(re.findall(r"[A-Z0-9]+", text.upper()))

@lru_cache(maxsize=1)
def _pinned_stations():
    import warehouse_snowflake
    # Namespace package in this repo; load the same immutable source as the pilot.
    data = Path(next(iter(warehouse_snowflake.__path__))) / "data"
    manifest = json.loads((data / "manifest.json").read_text(encoding="utf-8"))
    raw = (data / "gainesville.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest["sources"]["gainesville"]["sha256"]:
        raise ValueError("Pinned source hash mismatch")
    records = json.loads(raw)
    return tuple((str(row["station"]), _normalize(str(row["street"])), str(row["block"]))
                 for row in records if row.get("street") and row.get("block") is not None)

def _named_station(question: str) -> str:
    """Require exact, unique block/street in the pinned source (no fuzzy join)."""
    normalized = _normalize(question)
    matched = set()
    # Match contiguous street/block phrase to avoid false matches from e.g. N/S MAIN ST.
    for station, street, block in _pinned_stations():
        phrases = (f"{block} BLOCK OF {street}", f"{block} BLOCK {street}",
                   f"{street} {block} BLOCK", f"{street} BLOCK {block}")
        if any(re.search(r"(?:^| )" + re.escape(p) + r"(?: |$)", normalized) for p in phrases):
            matched.add(station)
    if len(matched) != 1:
        raise UnsupportedQuestion("Use a single exact Gainesville street/block, or a source-prefixed station ID.")
    return "gainesville:" + matched.pop()

def parse_intent(question: str) -> QueryIntent:
    if not 1 <= len(question) <= MAX_QUESTION or _UNSAFE.search(question):
        raise UnsupportedQuestion("Unsupported or unsafe query. Ask for a historical snapshot record, source or spatial candidates.")
    identifiers = _ID.findall(question)
    if any(noun and ((source.lower() == "gainesville" and noun.lower() != "station")
                     or (source.lower() == "fdot" and noun.lower() == "station"))
           for source, noun, _ in identifiers):
        raise UnsupportedQuestion("Gainesville uses station IDs; FDOT uses object or segment IDs.")
    ids = {f"{source.lower()}:{number}" for source, _, number in identifiers}
    if len(ids) > 1:
        raise UnsupportedQuestion("Ask for one source feature at a time.")
    metrics = {m.upper() for m in re.findall(r"\b(?:AADT|ADT)\b", question, re.I)}
    # Station IDs and block numbers sometimes look like years.
    without_identifiers = re.sub(r"\b(?:[0-9]+\s+block|block\s+[0-9]+)\b", "", _ID.sub("", question), flags=re.I)
    years = {int(y) for y in re.findall(r"\b(?:19|20)[0-9]{2}\b", without_identifiers)}
    wants_candidates = bool(re.search(r"\b(?:candidates?|within)\b", question, re.I))
    wants_source = bool(re.search(r"\b(?:source|provenance|citation|dataset|hash)\b", question, re.I))
    if not ids:
        if wants_candidates or wants_source or "gainesville" not in question.lower():
            raise UnsupportedQuestion("Use a source-prefixed ID or an exact historical Gainesville block question.")
        fid = _named_station(question)
        search = True
    else:
        fid = next(iter(ids))
        search = False
    if wants_candidates:
        if metrics or years or wants_source or not fid.startswith("gainesville:") or not re.search(r"\b100\s*(?:m|meters?|metres?)\b", question, re.I):
            raise UnsupportedQuestion("Candidate lookup requires a Gainesville station and exactly 100 meters.")
        return QueryIntent("candidates", fid)
    if wants_source and not metrics and not years:
        return QueryIntent("provenance", fid)
    if len(metrics) != 1 or len(years) != 1:
        raise UnsupportedQuestion("Supply one ADT/AADT metric and one observation year.")
    metric, year = next(iter(metrics)), next(iter(years))
    if not ((fid.startswith("gainesville:") and metric == "ADT" and year in (2014, 2015, 2016))
            or (fid.startswith("fdot:") and metric == "AADT" and year == 2025)):
        raise UnsupportedQuestion("Only Gainesville ADT 2014–2016 and FDOT AADT 2025 are in this snapshot.")
    return QueryIntent("observation", fid, metric, year, search)

def connect_profile(profile: str, timeout: int):
    import snowflake.connector  # optional dependency; default legacy path never imports it
    conn = snowflake.connector.connect(
        connection_name=profile, paramstyle="pyformat", login_timeout=10,
        network_timeout=timeout, socket_timeout=timeout,
        session_parameters={"STATEMENT_TIMEOUT_IN_SECONDS": timeout,
                            "QUERY_TAG": "transgis-snapshot-app"},
    )
    try:
        with conn.cursor() as cur:
            cur.execute("USE SECONDARY ROLES NONE")
    except Exception:
        conn.close()
        raise
    return conn

def execute_snapshot(question: str, intent: QueryIntent, profile: str, timeout: int):
    from warehouse_snowflake.cortex.ask_live import ask, SID
    if SID != SNAPSHOT_ID:
        raise RuntimeError("Unexpected snapshot version")
    conn = connect_profile(profile, timeout)
    try:
        return ask(conn, question, search=intent.requires_search,
                   plan_validator=intent.validate_plan, statement_timeout_seconds=timeout,
                   query_tag="transgis-snapshot-app", pin_search=True)
    finally:
        conn.close()

def _safe_source(value, fid):
    """Return only the pinned public source hosts, never arbitrary destinations."""
    if not isinstance(value, str):
        return None
    url = urlsplit(value)
    expected = "data.cityofgainesville.org" if fid.startswith("gainesville:") else "gis.fdot.gov"
    return value if url.scheme == "https" and url.netloc == expected else None

def unavailable(request: ChatRequest, guard: str, message: str, error=False) -> ChatResponse:
    return ChatResponse(provider="snowflake_snapshot", status="error" if error else "no_data",
                        message=message, conversation_id=request.conversation_id,
                        limitations=LIMITATIONS,
                        snapshot=SnapshotEvidence(snapshot_id=SNAPSHOT_ID, status="UNAVAILABLE", guard_status=guard))

def to_response(request: ChatRequest, intent: QueryIntent, result: dict) -> ChatResponse:
    """Serialize typed warehouse evidence only; model/search payloads and query ids stay private."""
    guard = result.get("guard_status")
    answer = result.get("answer", {})
    if guard != "VALID":
        return unavailable(request, "PLAN_REJECTED", "No authoritative snapshot answer: the typed plan did not pass the request and evidence checks.")
    status = answer.get("status")
    fid = answer.get("feature_id")
    if status not in ("OBSERVED", "CANDIDATE_ONLY", "UNAVAILABLE"):
        return unavailable(request, "INVALID_EVIDENCE", "The snapshot did not return a valid record.", error=True)
    if fid != intent.feature_id:
        return unavailable(request, "NO_PINNED_RECORD", "No matching record in the pinned public snapshot.")
    source_url = _safe_source(answer.get("source_url"), fid)
    digest = answer.get("payload_sha256")
    if not source_url or not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        return unavailable(request, "INVALID_PROVENANCE", "The snapshot returned no verifiable provenance.", error=True)
    fields = dict(snapshot_id=SNAPSHOT_ID, status=status, operation=intent.operation,
                  feature_id=fid, source_url=source_url, payload_sha256=digest,
                  guard_status="VALID", retrieved_at_utc=datetime.now(timezone.utc))
    if intent.operation == "observation":
        if status not in ("OBSERVED", "UNAVAILABLE") or answer.get("metric") != intent.metric or answer.get("year") != intent.year:
            return unavailable(request, "INVALID_EVIDENCE", "Observation evidence did not match the request.", error=True)
        fields.update(metric=intent.metric, year=intent.year)
        if status == "OBSERVED":
            value = answer.get("value")
            if type(value) not in (int, float) or not math.isfinite(value) or value < 0 or answer.get("unit") != "vehicles/day":
                return unavailable(request, "INVALID_EVIDENCE", "Observation evidence was not valid.", error=True)
            fields.update(value=value, unit="vehicles/day", source_field=answer.get("source_field"))
            message = f"Snapshot {intent.metric} for **{fid}**, {intent.year}: **{value:,} vehicles/day**. This is a historical published record, not a current traffic or intersection estimate."
        else:
            message = f"No observed {intent.metric} for **{fid}** in {intent.year} in the pinned snapshot. Missing values are not treated as zero."
    elif intent.operation == "provenance" and status == "OBSERVED":
        message = f"Source record **{fid}** was found in the pinned snapshot. Its official source and content hash are below."
    elif intent.operation == "candidates" and status == "CANDIDATE_ONLY":
        # The source view is restricted to spatial candidates within 100 metres.
        rows = answer.get("candidates", [])
        if not isinstance(rows, list) or len(rows) > 371:
            return unavailable(request, "INVALID_EVIDENCE", "The candidate result was not valid.", error=True)
        candidates = []
        for row in rows:
            segment_id, distance = row.get("segment_id"), row.get("distance_m")
            if not isinstance(segment_id, str) or not re.fullmatch(r"fdot:[0-9]{1,15}", segment_id) or type(distance) not in (int, float) or not math.isfinite(distance) or not 0 <= distance <= 100.000001:
                return unavailable(request, "INVALID_EVIDENCE", "The candidate result was not valid.", error=True)
            segment_url = _safe_source(row.get("source_url"), segment_id)
            if not segment_url:
                return unavailable(request, "INVALID_PROVENANCE", "Candidate source evidence was invalid.", error=True)
            candidates.append(SnapshotCandidate(segment_id=segment_id, distance_m=distance, source_url=segment_url))
        fields.update(candidates=candidates)
        message = f"**{len(candidates)}** FDOT segment candidate(s) within 100 metres of **{fid}**. Spatial proximity is not an entity match."
    else:
        return unavailable(request, "INVALID_EVIDENCE", "The snapshot evidence did not match the requested operation.", error=True)
    return ChatResponse(provider="snowflake_snapshot", status="no_data" if status == "UNAVAILABLE" else "answer",
                        message=message, conversation_id=request.conversation_id, limitations=LIMITATIONS,
                        sources=[{"feature_id": fid, "source_url": source_url, "payload_sha256": digest}],
                        snapshot=SnapshotEvidence(**fields))
