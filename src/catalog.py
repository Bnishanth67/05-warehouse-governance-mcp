"""Seeded DuckDB analytics warehouse and governed metric glossary."""

from __future__ import annotations

from typing import Dict

import duckdb

METRIC_GLOSSARY: Dict[str, dict] = {
    "net_revenue": {
        "owner": "finance_analytics",
        "sql": "SUM(amount_usd) FILTER (WHERE status = 'completed')",
        "description": "Total completed order revenue excluding refunded or cancelled orders.",
    },
    "sla_breach_rate": {
        "owner": "support_ops",
        "sql": "AVG(CASE WHEN resolution_minutes > sla_target_minutes THEN 1.0 ELSE 0.0 END)",
        "description": "Share of support tickets exceeding their severity SLA target.",
    },
    "refund_rate": {
        "owner": "billing_ops",
        "sql": "COUNT(*) FILTER (WHERE status = 'refunded') * 1.0 / COUNT(*)",
        "description": "Proportion of total orders resulting in a customer refund.",
    },
}


def create_governed_warehouse() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    con.execute(
        """
        CREATE TABLE orders (
            order_id VARCHAR,
            customer_id VARCHAR,
            region VARCHAR,
            amount_usd DOUBLE,
            status VARCHAR
        );
        INSERT INTO orders VALUES
            ('ORD-1001', 'CUST-01', 'us-east', 420.0, 'completed'),
            ('ORD-1002', 'CUST-02', 'us-west', 190.0, 'completed'),
            ('ORD-1003', 'CUST-03', 'us-east', 310.0, 'refunded'),
            ('ORD-1004', 'CUST-01', 'eu-west', 650.0, 'completed');

        CREATE TABLE support_tickets (
            ticket_id VARCHAR,
            customer_id VARCHAR,
            severity VARCHAR,
            resolution_minutes INTEGER,
            sla_target_minutes INTEGER
        );
        INSERT INTO support_tickets VALUES
            ('TCK-501', 'CUST-01', 'P1', 42, 30),
            ('TCK-502', 'CUST-02', 'P2', 20, 60),
            ('TCK-503', 'CUST-03', 'P1', 18, 30),
            ('TCK-504', 'CUST-03', 'P2', 75, 60);

        SET enable_external_access = false;
        SET lock_configuration = true;
        """
    )
    return con
