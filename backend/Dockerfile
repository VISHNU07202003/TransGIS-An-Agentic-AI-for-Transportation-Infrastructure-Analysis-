FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt backend/requirements-snowflake.txt ./
ARG INSTALL_SNOWFLAKE=false
RUN pip install --no-cache-dir -r requirements.txt && \
    if [ "$INSTALL_SNOWFLAKE" = "true" ]; then pip install --no-cache-dir -r requirements-snowflake.txt; fi

COPY backend/ .
COPY warehouse_snowflake/__init__.py warehouse_snowflake/__init__.py
COPY warehouse_snowflake/cortex/__init__.py warehouse_snowflake/cortex/ask_live.py warehouse_snowflake/cortex/generate.py warehouse_snowflake/cortex/generate_v2.py warehouse_snowflake/cortex/
COPY warehouse_snowflake/data/ warehouse_snowflake/data/

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
