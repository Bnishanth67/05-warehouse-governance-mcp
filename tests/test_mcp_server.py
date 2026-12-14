"""Tests for SQL guardrails, DuckDB governance tools, and MCP JSON-RPC 2.0 protocol."""

import json
import pytest

from src.server import WarehouseGovernanceMCPServer
from src.sql_guard import UnsafeSQLError, validate_and_enforce_limit


def test_sql_guard_blocks_writes_and_enforces_limit():
    assert validate_and_enforce_limit("SELECT * FROM orders") == "SELECT * FROM orders LIMIT 100"
    with pytest.raises(UnsafeSQLError):
        validate_and_enforce_limit("DROP TABLE orders")
    with pytest.raises(UnsafeSQLError):
        validate_and_enforce_limit("SELECT * FROM orders; DELETE FROM orders")


def test_mcp_protocol_initialize_tools_and_resources():
    srv = WarehouseGovernanceMCPServer()

    init_resp = srv.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init_resp["result"]["serverInfo"]["name"] == "warehouse-governance-mcp"

    tools_resp = srv.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    tool_names = {t["name"] for t in tools_resp["result"]["tools"]}
    assert {"list_tables", "run_guarded_sql", "get_metric_definition", "run_data_quality_check"} <= tool_names

    sql_resp = srv.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "run_guarded_sql", "arguments": {"sql": "SELECT region, SUM(amount_usd) AS rev FROM orders GROUP BY 1"}},
        }
    )
    payload = json.loads(sql_resp["result"]["content"][0]["text"])
    assert payload["row_count"] == 3

    dq_resp = srv.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "run_data_quality_check", "arguments": {"table_name": "orders", "key_column": "order_id"}},
        }
    )
    dq = json.loads(dq_resp["result"]["content"][0]["text"])
    assert dq["passed"] is True

    res_resp = srv.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "resources/read",
            "params": {"uri": "warehouse://catalog/metrics"},
        }
    )
    assert "net_revenue" in res_resp["result"]["contents"][0]["text"]
