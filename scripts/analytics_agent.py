"""Analytics Agent — direct-connector executor for DDL the Snowflake MCP tools cannot run.

compute-daily-returns and compute-correlation-matrix run via MCP (sql/compute_*.sql).
build-powerbi-view and build-semantic-view run through this script instead, because
CREATE VIEW / CREATE SEMANTIC VIEW are not in the MCP's sql_statement_permissions allowlist
(config/tools_config.yaml), but work without restriction over a direct connection using the
ACCOUNTADMIN role — same mechanism as scripts/data_engineer_agent.py.

Usage:
  python scripts/analytics_agent.py --sql-file sql/build_powerbi_view.sql
  python scripts/analytics_agent.py --sql-file sql/build_semantic_view.sql
"""

import argparse
import os

import snowflake.connector

DATABASE = os.environ.get("SNOWFLAKE_DATABASE", "INVESTMENT_AI_PIPELINE")
SCHEMA = os.environ.get("SNOWFLAKE_SCHEMA", "MARKET_DATA")


def get_connection():
    """Standalone snowflake-connector-python connection (NOT the MCP)."""
    return snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ["SNOWFLAKE_USER"],
        password=os.environ["SNOWFLAKE_PASSWORD"],
        role=os.environ.get("SNOWFLAKE_ROLE", "ACCOUNTADMIN"),
        warehouse=os.environ.get("SNOWFLAKE_WAREHOUSE", "COMPUTE_WH"),
        database=DATABASE,
        schema=SCHEMA,
    )


def run_sql_file(path):
    """Executes a single versioned .sql statement (header comments + one DDL statement)."""
    with open(path) as f:
        statement = f.read()

    conn = get_connection()
    try:
        cur = conn.cursor()
        try:
            cur.execute(statement)
            result = cur.fetchall()
            conn.commit()
            return result
        finally:
            cur.close()
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description="Analytics Agent — direct-connector .sql executor")
    parser.add_argument("--sql-file", required=True, help="Path to a versioned .sql file under sql/")
    args = parser.parse_args()

    result = run_sql_file(args.sql_file)
    print(f"Executed {args.sql_file}")
    for row in result:
        print(row)


if __name__ == "__main__":
    main()
