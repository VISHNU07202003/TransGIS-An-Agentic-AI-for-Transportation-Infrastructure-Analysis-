-- Run after task terminal state confirmed and verification outputs saved.
-- No unrelated resources touched. Leave evidence tables intact by default.
USE ROLE ACCOUNTADMIN;
USE DATABASE TG_PORTFOLIO_DEMO_DB;
USE SCHEMA PILOT;
ALTER TASK TG_LAB_CDC_TASK_V1 SUSPEND;
SHOW TASKS LIKE 'TG_LAB_CDC_TASK_V1';
-- No scheduling is enabled. Drop the task/stream to ensure no ongoing execution.
DROP TASK TG_LAB_CDC_TASK_V1;
DROP STREAM TG_LAB_CDC_STREAM_V1;
-- Optional: only after reviewed evidence, drop lab-specific scratch objects.
-- DROP VIEW TG_LAB_READ_V1;
-- DROP TABLE TG_LAB_CLONE_V1;
-- DROP TABLE TG_LAB_RESTORE_V1;
-- DROP TABLE TG_LAB_RECOVERY_V1;
-- DROP TABLE TG_LAB_CDC_SOURCE_V1;
-- DROP TABLE TG_LAB_CDC_AUDIT_V1;
-- Coordinate with other active TransGIS work before suspending shared pilot warehouse.
ALTER WAREHOUSE TG_DEMO_WH SUSPEND;
SHOW WAREHOUSES LIKE 'TG_DEMO_WH';
