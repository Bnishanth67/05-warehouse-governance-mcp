"""Standards-compliant JSON-RPC 2.0 MCP Server (stdio) for Warehouse Governance."""

from __future__ import annotations

import json
import sys
from typing import Any, Dict, List

import duckdb

from src.catalog import METRIC_GLOSSARY, create_governed_warehouse
from src.sql_guard import UnsafeSQLError, validate_and_enforce_limit


class WarehouseGovernanceMCPServer:
    SERVER_INFO = {"name": "warehouse-governance-mcp", "version": "1.0.0"}
    PROTOCOL_VERSION = "2024-11-05"

    def __init__(self, con: duckdb.DuckDBPyConnection | None = None) -> None:
        self.con = con or create_governed_warehouse()

    # --- Tool implementations ---
    def list_tables(self) -> List[str]:
        rows = self.con.execute("SHOW TABLES").fetchall()
        return [r[0] for r in rows]

    def describe_table(self, table_name: str) -> List[Dict[str, str]]:
        if table_name not in set(self.list_tables()):
            raise ValueError(f"Unknown table: {table_name}")
        rows = self.con.execute(f"DESCRIBE {table_name}").fetchall()
        return [{"column": r[0], "type": r[1], "nullable": r[2]} for r in rows]

    def run_guarded_sql(self, sql: str, max_limit: int = 100) -> Dict[str, Any]:
        safe_sql = validate_and_enforce_limit(sql, max_limit=max_limit)
        cur = self.con.execute(safe_sql)
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        return {"executed_sql": safe_sql, "row_count": len(rows), "rows": rows}

    def get_metric_definition(self, metric_name: str) -> Dict[str, Any]:
        key = metric_name.strip().lower()
        if key not in METRIC_GLOSSARY:
            raise ValueError(f"Unknown governed metric '{metric_name}'. Available: {sorted(METRIC_GLOSSARY)}")
        return {"metric": key, **METRIC_GLOSSARY[key]}

    def run_data_quality_check(self, table_name: str, key_column: str) -> Dict[str, Any]:
        if table_name not in set(self.list_tables()):
            raise ValueError(f"Unknown table: {table_name}")
        cols = {c["column"] for c in self.describe_table(table_name)}
        if key_column not in cols:
            raise ValueError(f"Unknown column '{key_column}' in '{table_name}'")
        total, non_null, distinct_cnt = self.con.execute(
            f"SELECT COUNT(*), COUNT({key_column}), COUNT(DISTINCT {key_column}) FROM {table_name}"
        ).fetchone()
        return {
            "table": table_name,
            "key_column": key_column,
            "total_rows": total,
            "null_count": total - non_null,
            "duplicate_count": non_null - distinct_cnt,
            "passed": (total - non_null == 0) and (non_null - distinct_cnt == 0),
        }

    # --- MCP JSON-RPC 2.0 dispatcher ---
    def handle_request(self, req: Dict[str, Any]) -> Dict[str, Any] | None:
        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}

        if method == "notifications/initialized":
            return None

        try:
            if method == "initialize":
                result = {
                    "protocolVersion": self.PROTOCOL_VERSION,
                    "capabilities": {
                        "tools": {},
                        "resources": {},
                        "prompts": {},
                    },
                    "serverInfo": self.SERVER_INFO,
                }
            elif method == "tools/list":
                result = {
                    "tools": [
                        {"name": "list_tables", "description": "List governed DuckDB tables.", "inputSchema": {"type": "object", "properties": {}}},
                        {"name": "describe_table", "description": "Inspect table columns and types.", "inputSchema": {"type": "object", "properties": {"table_name": {"type": "string"}}, "required": ["table_name"]}},
                        {"name": "run_guarded_sql", "description": "Execute read-only SELECT SQL with automatic LIMIT.", "inputSchema": {"type": "object", "properties": {"sql": {"type": "string"}}, "required": ["sql"]}},
                        {"name": "get_metric_definition", "description": "Fetch certified KPI formula and owner.", "inputSchema": {"type": "object", "properties": {"metric_name": {"type": "string"}}, "required": ["metric_name"]}},
                        {"name": "run_data_quality_check", "description": "Check key uniqueness and null count.", "inputSchema": {"type": "object", "properties": {"table_name": {"type": "string"}, "key_column": {"type": "string"}}, "required": ["table_name", "key_column"]}},
                    ]
                }
            elif method == "tools/call":
                name = params.get("name")
                args = params.get("arguments") or {}
                dispatch = {
                    "list_tables": lambda a: self.list_tables(),
                    "describe_table": lambda a: self.describe_table(a["table_name"]),
                    "run_guarded_sql": lambda a: self.run_guarded_sql(a["sql"]),
                    "get_metric_definition": lambda a: self.get_metric_definition(a["metric_name"]),
                    "run_data_quality_check": lambda a: self.run_data_quality_check(a["table_name"], a["key_column"]),
                }
                if name not in dispatch:
                    raise ValueError(f"Unknown tool: {name}")
                payload = dispatch[name](args)
                result = {"content": [{"type": "text", "text": json.dumps(payload, indent=2)}]}
            elif method == "resources/list":
                result = {
                    "resources": [
                        {"uri": "warehouse://catalog/metrics", "name": "Governed Metric Glossary", "mimeType": "application/json"},
                        {"uri": "warehouse://catalog/schema", "name": "Warehouse Table List", "mimeType": "application/json"},
                    ]
                }
            elif method == "resources/read":
                uri = params.get("uri")
                if uri == "warehouse://catalog/metrics":
                    data = METRIC_GLOSSARY
                elif uri == "warehouse://catalog/schema":
                    data = {t: self.describe_table(t) for t in self.list_tables()}
                else:
                    raise ValueError(f"Unknown resource URI: {uri}")
                result = {"contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps(data, indent=2)}]}
            elif method == "prompts/list":
                result = {
                    "prompts": [
                        {"name": "root_cause_analysis", "description": "Structured prompt to investigate KPI anomalies using governed SQL."}
                    ]
                }
            elif method == "prompts/get":
                result = {
                    "messages": [
                        {"role": "user", "content": {"type": "text", "text": "Use list_tables, get_metric_definition, and run_guarded_sql to diagnose the KPI shift."}}
                    ]
                }
            else:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}

            return {"jsonrpc": "2.0", "id": req_id, "result": result}
        except (UnsafeSQLError, ValueError, KeyError, duckdb.Error) as exc:
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32000, "message": str(exc)}}


def serve_stdio() -> None:
    server = WarehouseGovernanceMCPServer()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        req = json.loads(line)
        resp = server.handle_request(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    serve_stdio()
