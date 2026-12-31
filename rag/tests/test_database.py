"""The SQL tool, parked for version 2: its safety walls still hold."""

import os
import sqlite3

import pytest

from app.generation.generator import (
    write_sql,
)
from app.tools.database import SqlDatabase, UnsafeQuery, check_sql, column_type, load_csv_table
from tests.fakes import ScriptedLLM


@pytest.fixture
def database(tmp_path) -> SqlDatabase:
    return SqlDatabase(tmp_path / "northwind.db")


# ---------------------------------------------------------------
# The company database: text-to-SQL, run safely
# ---------------------------------------------------------------
def test_database_is_built_from_the_seed_and_answers_selects(database):
    assert not database.path.exists()
    schema = database.schema()  # created on first use
    assert database.path.exists()
    assert "CREATE TABLE employees" in schema
    assert "'full-time', 'part-time' or 'contractor'" in schema  # comments guide the LLM
    result = database.run("SELECT COUNT(*) AS n FROM employees WHERE contract = 'part-time'")
    assert result.columns == ["n"] and result.rows == [(4,)]


@pytest.mark.parametrize("sql", [
    "DELETE FROM employees",                              # wall 1: not a SELECT
    "SELECT 1; DROP TABLE offices",                       # wall 1: two statements
    "ATTACH DATABASE 'other.db' AS other",                # wall 1
    "PRAGMA table_info(employees)",                       # wall 1
    "WITH gone AS (SELECT 1) DELETE FROM employees",      # passes wall 1, stopped by wall 3
    "SELECT * FROM pragma_table_info('employees')",       # a PRAGMA in disguise: wall 3
])
def test_unsafe_queries_are_refused(database, sql):
    with pytest.raises((UnsafeQuery, sqlite3.DatabaseError)):
        database.run(sql)
    assert database.run("SELECT COUNT(*) FROM employees").rows == [(31,)]  # nothing changed


def test_the_file_is_read_only_even_without_the_other_walls(database):
    connection = database.connect()
    connection.set_authorizer(None)  # take wall 3 down: wall 2 still holds
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        connection.execute("DELETE FROM employees")
    connection.close()


def test_long_results_are_capped(tmp_path):
    database = SqlDatabase(tmp_path / "n.db", max_rows=5)
    result = database.run("SELECT name FROM employees")
    assert len(result.rows) == 5 and result.truncated
    assert result.as_table().endswith("(only the first 5 rows)")


def test_a_result_becomes_a_citable_passage(database):
    sql = "SELECT name FROM employees WHERE job_title = 'CFO'"
    document = database.document(sql, database.run(sql))
    assert "SELECT name" in document.page_content and "| Robert Chen |" in document.page_content
    assert document.metadata == {"source": "northwind.db", "section": "SQL query",
                                 "origin": "database", "file_type": "sql"}


def test_check_sql_strips_one_trailing_semicolon():
    assert check_sql("  SELECT 1; ") == "SELECT 1"


def test_write_sql_takes_the_query_out_of_a_markdown_fence():
    llm = ScriptedLLM(replies=["Here you go:\n```sql\nSELECT 1\n```"])
    assert write_sql(llm, "anything", "CREATE TABLE t (x)") == "SELECT 1"


# ---------------------------------------------------------------
# The agent: the LLM decides (ReAct)
# ---------------------------------------------------------------
# ---------------------------------------------------------------
# The API
# ---------------------------------------------------------------


def test_every_csv_in_data_database_becomes_a_table(database):
    assert database.run("SELECT COUNT(*) FROM expense_claims").rows == [(300,)]
    assert database.run("SELECT COUNT(*) FROM budgets").rows == [(36,)]
    travel = database.run(
        "SELECT d.name, ROUND(SUM(c.amount_usd), 2) FROM expense_claims c "
        "JOIN employees e ON e.id = c.employee_id JOIN departments d ON d.id = e.department_id "
        "WHERE c.category = 'travel' AND c.status = 'approved' GROUP BY d.name")
    assert len(travel.rows) == 6  # the CSV joins the tables written in SQL


def test_csv_columns_get_the_type_their_values_fit():
    assert column_type(["1", "2", ""]) == "INTEGER"
    assert column_type(["1", "2.50"]) == "REAL"
    assert column_type(["2026-01-05", "7"]) == "TEXT"


def test_a_csv_with_names_sql_cannot_take_is_refused(tmp_path):
    bad = tmp_path / "sales.csv"
    bad.write_text("region,total sales\nEU,5\n", encoding="utf-8")
    with pytest.raises(ValueError, match="'total sales' can't be a table or column name"):
        load_csv_table(sqlite3.connect(":memory:"), bad)


def test_the_schema_lists_row_counts_and_the_values_of_short_text_columns(database):
    schema = database.schema()
    assert "CREATE TABLE expense_claims (\n    -- loaded from data/database/expense_claims.csv" \
        in schema
    assert "-- 300 rows" in schema
    assert ("-- values of category: 'client entertainment', 'equipment', 'lodging', 'meals', "
            "'training', 'travel'") in schema
    assert "-- values of status: 'approved', 'pending', 'rejected'" in schema
    assert "values of name: 'Engineering'" in schema  # departments: 6 names, listed
    assert "values of job_title" not in schema  # too many to list
    assert "values of claim_date" not in schema


def test_the_schema_is_read_through_the_walls(database):
    """describe_table needs no PRAGMA, so the authorizer can keep refusing every PRAGMA."""
    with pytest.raises(sqlite3.DatabaseError, match="not authorized"):
        database.run("SELECT * FROM pragma_table_info('budgets')")


def test_the_database_is_rebuilt_when_its_data_changes(database):
    database.ensure()
    os.utime(database.path, (1, 1))  # pretend it was built long before the CSV files
    database.ensure()
    assert database.path.stat().st_mtime > 1  # rebuilt from the newer files
    built = database.path.stat().st_mtime
    database.ensure()
    assert database.path.stat().st_mtime == built  # up to date: left alone
