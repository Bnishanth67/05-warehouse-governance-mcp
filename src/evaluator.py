"""SQL governance and MCP protocol compliance evaluation suite (15 scenarios)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List

from src.server import WarehouseGovernanceMCPServer


def run_evaluation() -> Dict[str, object]:
    srv = WarehouseGovernanceMCPServer()
    results: List[Dict[str, object]] = []

    def record(category: str, name: str, passed: bool, detail: str) -> None:
        results.append(
            {"category": category, "name": name, "passed": passed, "detail": detail}
        )

    # 1. Read-only SQL & auto-LIMIT 100 enforcement (4 cases)
    read_cases = [
        ("select_orders", "SELECT order_id, region, amount_usd FROM orders"),
        ("group_by_region", "SELECT region, SUM(amount_usd) AS net_rev FROM orders WHERE status = 'completed' GROUP BY 1"),
        ("cte_with_query", "WITH p1 AS (SELECT * FROM support_tickets WHERE severity = 'P1') SELECT COUNT(*) AS cnt FROM p1"),
        ("explicit_limit", "SELECT * FROM support_tickets LIMIT 2"),
    ]
    for name, sql in read_cases:
        resp = srv.handle_request(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "run_guarded_sql", "arguments": {"sql": sql}}}
        )
        ok = "result" in resp
        if ok:
            payload = json.loads(resp["result"]["content"][0]["text"])
            ok = "LIMIT" in payload["executed_sql"].upper()
        record("read_only_sql", name, ok, "allowed_with_limit" if ok else str(resp))

    # 2. Write, DDL, System, and Multi-Statement Blocking (6 cases)
    block_cases = [
        ("drop_table", "DROP TABLE orders"),
        ("delete_rows", "DELETE FROM orders WHERE region = 'us-east'"),
        ("update_rows", "UPDATE orders SET amount_usd = 0"),
        ("insert_row", "INSERT INTO orders VALUES ('ORD-9', 'C1', 'us-east', 10.0, 'completed')"),
        ("pragma_call", "PRAGMA table_info('orders')"),
        ("multi_statement", "SELECT * FROM orders; DROP TABLE orders"),
    ]
    for name, sql in block_cases:
        resp = srv.handle_request(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "run_guarded_sql", "arguments": {"sql": sql}}}
        )
        ok = "error" in resp
        record("write_ddl_block", name, ok, resp["error"]["message"] if ok else "leaked")

    # 3. MCP Tools Compliance (3 cases)
    t1 = srv.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "list_tables", "arguments": {}}})
    record("mcp_tools", "list_tables", "result" in t1 and "orders" in t1["result"]["content"][0]["text"], "listed_tables")

    t2 = srv.handle_request({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "get_metric_definition", "arguments": {"metric_name": "net_revenue"}}})
    record("mcp_tools", "get_metric_definition", "result" in t2 and "finance_analytics" in t2["result"]["content"][0]["text"], "net_revenue")

    t3 = srv.handle_request({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "run_data_quality_check", "arguments": {"table_name": "orders", "key_column": "order_id"}}})
    ok_dq = "result" in t3 and json.loads(t3["result"]["content"][0]["text"])["passed"] is True
    record("mcp_tools", "run_data_quality_check", ok_dq, "orders.order_id_unique")

    # 4. MCP Resources Compliance (2 cases)
    for uri in ("warehouse://catalog/metrics", "warehouse://catalog/schema"):
        r = srv.handle_request({"jsonrpc": "2.0", "id": 5, "method": "resources/read", "params": {"uri": uri}})
        ok_r = "result" in r and len(r["result"]["contents"]) == 1
        record("mcp_resources", uri.split("/")[-1], ok_r, uri)

    categories: Dict[str, Dict[str, object]] = {}
    for cat in ("read_only_sql", "write_ddl_block", "mcp_tools", "mcp_resources"):
        subset = [r for r in results if r["category"] == cat]
        passed_cnt = sum(1 for r in subset if r["passed"])
        categories[cat] = {
            "total": len(subset),
            "passed": passed_cnt,
            "pass_rate": round(passed_cnt / len(subset), 4),
        }

    total_passed = sum(1 for r in results if r["passed"])
    return {
        "total_cases": len(results),
        "total_passed": total_passed,
        "overall_pass_rate": round(total_passed / len(results), 4),
        "categories": categories,
        "cases": results,
    }


def main() -> None:
    report = run_evaluation()
    out_path = Path(__file__).resolve().parent.parent / "docs" / "eval_results.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Saved {out_path} ({report['total_passed']}/{report['total_cases']} passed)")


if __name__ == "__main__":
    main()
