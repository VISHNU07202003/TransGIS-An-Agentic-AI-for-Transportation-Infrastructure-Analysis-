"""Loopback-only browser/DOM fixture: fake connector and legacy response, never cloud."""
import hashlib
import json
import os
from pathlib import Path
import tempfile

ROOT = Path(__file__).resolve().parents[2]

def main():
    with tempfile.TemporaryDirectory(prefix="transgis-ui-smoke-") as scratch:
        os.environ.update(
            APP_ENV="test",
            AUTH_MODE="required",
            SNOWFLAKE_SNAPSHOT_ENABLED="true",
            SNOWFLAKE_SNAPSHOT_PROFILE="fixture",
            STATE_DATABASE_URL=f"sqlite:///{Path(scratch, 'state.db').as_posix()}",
            AUTH_TOKENS_JSON=json.dumps([{
                "subject": "analyst", "role": "analyst",
                "sha256": hashlib.sha256(b"local-fixture-token-DO-NOT-USE-IN-PRODUCTION").hexdigest(),
            }]),
        )
        # Invoke as a module from backend/. Imports happen only after fixture setup.
        from app.main import app
        from app.services import snowflake_snapshot as snapshot
        from app.api import routes_chat
        from app.schemas import ChatResponse
        from fastapi.staticfiles import StaticFiles
        from tests.test_snapshot_chat import FakeConnection
        from app.operational import get_store
        import uvicorn

        class LegacyFixture:
            def process_query(self, request, db):
                return ChatResponse(status="answer", message="Legacy provider fixture")

        routes_chat.TransportationAgent = LegacyFixture
        snapshot.connect_profile = lambda *args: FakeConnection()
        if (ROOT / "frontend/dist").is_dir():
            app.mount("/", StaticFiles(directory=ROOT / "frontend/dist", html=True), name="frontend")
        try:
            uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("TRANSGIS_SMOKE_PORT", "18100")))
        finally:
            get_store().engine.dispose()
            get_store.cache_clear()

if __name__ == "__main__":
    main()
