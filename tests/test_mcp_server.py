"""Tests for SQL guardrails, DuckDB governance tools, and MCP JSON-RPC 2.0 protocol."""

import json
import pytest

from src.server import WarehouseGovernanceMCPServer
from src.sql_guard import UnsafeSQLError, validate_and_enforce_limit


def test_sql_guard_blocks_writes_and_enforces_limit():
    assert (
        validate_and_enforce_limit("SELECT * FROM orders")
        == "SELECT * FROM (\nSELECT * FROM orders\n) AS q LIMIT 100"
    )
    assert (
        validate_and_enforce_limit("SELECT * FROM orders LIMIT 50000")
        == "SELECT * FROM (\nSELECT * FROM orders LIMIT 50000\n) AS q LIMIT 100"
    )
    for bad_sql in [
        "DROP TABLE orders",
        "SELECT * FROM orders; DELETE FROM orders",
        "SELECT * FROM orders -- comment",
        "SELECT * FROM orders /* comment */",
        "SELECT * FROM read_text('/etc/hostname')",
        "SELECT * FROM glob('/etc/*')",
        "SELECT * FROM read_csv_auto('/etc/passwd')",
        "SELECT * FROM duckdb_tables()",
        "SELECT * FROM information_schema.tables",
    ]:
        with pytest.raises(UnsafeSQLError):
            validate_and_enforce_limit(bad_sql)


def test_mcp_sql_guard_blocks_files_clamps_range_and_allows_select_with():
    srv = WarehouseGovernanceMCPServer()

    for bad_sql in [
        "SELECT * FROM read_text('/etc/hostname')",
        "SELECT * FROM glob('/etc/*')",
    ]:
        resp = srv.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 10,
                "method": "tools/call",
                "params": {"name": "run_guarded_sql", "arguments": {"sql": bad_sql}},
            }
        )
        assert "error" in resp

    range_resp = srv.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 11,
            "method": "tools/call",
            "params": {
                "name": "run_guarded_sql",
                "arguments": {"sql": "SELECT * FROM range(100000) LIMIT 50000"},
            },
        }
    )
    range_payload = json.loads(range_resp["result"]["content"][0]["text"])
    assert range_payload["row_count"] <= 100
    assert range_payload["row_count"] == 100

    with_resp = srv.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 12,
            "method": "tools/call",
            "params": {
                "name": "run_guarded_sql",
                "arguments": {
                    "sql": "WITH p1 AS (SELECT * FROM support_tickets WHERE severity = 'P1') SELECT COUNT(*) AS cnt FROM p1"
                },
            },
        }
    )
    with_payload = json.loads(with_resp["result"]["content"][0]["text"])
    assert with_payload["rows"][0]["cnt"] == 2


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
