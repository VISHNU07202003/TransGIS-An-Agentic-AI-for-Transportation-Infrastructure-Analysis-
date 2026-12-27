"""Validate pinned actual lab exports without any Snowflake connection."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "evidence"

def read(name, directory=ROOT):
    with (directory / name).open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

def verify(directory=ROOT):
    recover, = read("time_travel_clone.csv", directory)
    assert all(int(recover[k]) == 3 for k in ("SOURCE_RESTORED", "SNAPSHOT_CLONE", "HISTORICAL_CLONE", "SECURE_VIEW_ROWS"))
    history = read("recovery_query_history.csv", directory)
    assert {r["STEP"] for r in history} == {"ZERO_COPY_CLONE", "DELETE", "HISTORICAL_CLONE", "RESTORE"}
    assert all(r["EXECUTION_STATUS"] == "SUCCESS" and r["QUERY_ID"] for r in history)
    rbac = read("rbac_query_history.csv", directory)
    assert len(rbac) == 2 and all(r["ROLE_NAME"] == "TG_SNOWPRO_READER_LAB_V1" for r in rbac)
    assert [r["EXECUTION_STATUS"] for r in rbac] == ["SUCCESS", "FAILED_WITH_ERROR"]
    assert rbac[1]["ERROR_CODE"] == "2003" and "not authorized" in rbac[1]["ERROR_MESSAGE"].lower()
    cdc, = read("task_execution.csv", directory)
    assert cdc["STATE"] == "SUCCEEDED" and cdc["SCHEDULED_FROM"] == "EXECUTE TASK"
    assert tuple(int(cdc[k]) for k in ("AUDIT_ROWS", "DISTINCT_EVENTS", "STREAM_ROWS_AFTER")) == (2, 2, 0)
    queries = read("query_history.csv", directory)
    assert len(queries) == 2 and len({r["QUERY_ID"] for r in queries}) == 2
    assert all(r["EXECUTION_STATUS"] == "SUCCESS" and r["WAREHOUSE_NAME"] == "TG_DEMO_WH" for r in queries)
    metering = read("warehouse_metering.csv", directory)
    assert metering and all(r["WAREHOUSE_NAME"] == "TG_DEMO_WH" for r in metering)
    shutdown, = read("warehouse_shutdown.csv", directory)
    assert shutdown["name"] == "TG_DEMO_WH" and shutdown["state"] == "SUSPENDED"
    return {"time_travel_clone": "PASS", "rbac_query_history": "PASS", "cdc": "PASS",
            "query_telemetry": "PASS", "warehouse_metering": "OBSERVED",
            "per_query_attribution": "PENDING_AT_EXECUTION", "warehouse_shutdown": "SUSPENDED"}

if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
