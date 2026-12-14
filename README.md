# Warehouse Governance MCP Server

Standards-compliant JSON-RPC 2.0 Model Context Protocol (MCP) stdio server exposing DuckDB warehouse inspection, guarded read-only SQL execution, governed KPI definitions, and data quality checks.

> Live interactive demo available at `/mcp` in `06-ai-copilot-fastapi-docker` (with live SQL execution, `tools/call` + `resources/read` protocol buttons, and a Raw JSON-RPC 2.0 Inspector).

## Exposed MCP Surface
- **Tools**: `list_tables`, `describe_table`, `run_guarded_sql`, `get_metric_definition`, `run_data_quality_check`
- **Resources**: `warehouse://catalog/metrics`, `warehouse://catalog/schema`
- **Prompts**: `root_cause_analysis`
- **SQL Guardrails (`src/sql_guard.py`)**: Blocks `INSERT`/`UPDATE`/`DELETE`/`DROP`/`ALTER`/`COPY`/`PRAGMA`/multi-statement injection and auto-appends `LIMIT 100`.

## SQL Governance & MCP Protocol Benchmark (15 Scenarios)

Generated via `python -m src.evaluator` (`docs/eval_results.json`):

| Category | Cases | Passed | Pass Rate |
| :--- | :---: | :---: | :---: |
| `read_only_sql` (SELECT / WITH + LIMIT 100) | 4 | 4 | 100.0% |
| `write_ddl_block` (DROP / DELETE / PRAGMA / ;) | 6 | 6 | 100.0% |
| `mcp_tools` (`tools/call` compliance) | 3 | 3 | 100.0% |
| `mcp_resources` (`resources/read` compliance) | 2 | 2 | 100.0% |
| **Overall** | **15** | **15** | **100.0%** |

## Usage
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m src.evaluator
pytest -v
python -m src.server
```
