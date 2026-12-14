# Warehouse Governance MCP Server

Standards-compliant JSON-RPC 2.0 Model Context Protocol (MCP) stdio server exposing DuckDB warehouse inspection, guarded read-only SQL execution, governed KPI definitions, and data quality checks.

## Exposed MCP Surface
- **Tools**: `list_tables`, `describe_table`, `run_guarded_sql`, `get_metric_definition`, `run_data_quality_check`
- **Resources**: `warehouse://catalog/metrics`, `warehouse://catalog/schema`
- **Prompts**: `root_cause_analysis`
- **SQL Guardrails (`src/sql_guard.py`)**: Blocks `INSERT`/`UPDATE`/`DELETE`/`DROP`/`ALTER`/`COPY`/multi-statement injection and auto-appends `LIMIT 100`.

## Usage
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest -v
python -m src.server
```
