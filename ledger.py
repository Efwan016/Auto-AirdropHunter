import json
import os
import time
import sqlite3
from pathlib import Path


DEFAULT_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state", "airdrop_ledger.db")

def get_connection(db_path=None):
    """Return a SQLite connection with row-friendly dict access."""
    if db_path is None:
        db_path = DEFAULT_DB_PATH

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def ensure_schema(conn):
    """Create tables if they do not exist yet."""
    conn.executescript(
        """
        PRAGMA journal_mode = WAL;
        PRAGMA foreign_keys = ON;

        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            funding_status TEXT,
            project_url TEXT,
            raw_tasks TEXT,
            decision TEXT,
            decision_reason TEXT,
            funding_amount REAL,
            has_tier1_vc INTEGER,
            source_message TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS execution_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            status TEXT NOT NULL,
            opened_url TEXT,
            proxy_used INTEGER,
            proxy_error TEXT,
            navigation_warning TEXT,
            started_at TEXT NOT NULL,
            finished_at TEXT NOT NULL,
            FOREIGN KEY(project_id) REFERENCES projects(id)
        );

        CREATE TABLE IF NOT EXISTS account_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER NOT NULL,
            project_id INTEGER NOT NULL,
            account_id TEXT NOT NULL,
            status TEXT NOT NULL,
            proxy_used INTEGER,
            proxy_skipped INTEGER,
            wallet_key TEXT,
            error TEXT,
            error_screenshot TEXT,
            opened_url TEXT,
            clicked_connect INTEGER,
            handled_metamask_popup INTEGER,
            filled_input INTEGER,
            clicked_submit INTEGER,
            filled_value TEXT,
            captcha_status TEXT,
            captcha_mode TEXT,
            captcha_site_key TEXT,
            captcha_url TEXT,
            otp_email TEXT,
            otp_code TEXT,
            wallet_setup_status TEXT,
            wallet_setup_reason TEXT,
            wallet_setup_screenshot TEXT,
            started_at TEXT NOT NULL,
            finished_at TEXT NOT NULL,
            FOREIGN KEY(run_id) REFERENCES execution_runs(id),
            FOREIGN KEY(project_id) REFERENCES projects(id)
        );

        CREATE TABLE IF NOT EXISTS tx_hashes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_result_id INTEGER NOT NULL,
            network TEXT,
            tx_hash TEXT,
            direction TEXT,
            amount_raw TEXT,
            status TEXT,
            recorded_at TEXT NOT NULL,
            FOREIGN KEY(account_result_id) REFERENCES account_results(id)
        );

        CREATE TABLE IF NOT EXISTS telegram_notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER,
            project_id INTEGER,
            chat_id TEXT,
            text TEXT,
            ok INTEGER,
            response_body TEXT,
            sent_at TEXT NOT NULL,
            FOREIGN KEY(run_id) REFERENCES execution_runs(id),
            FOREIGN KEY(project_id) REFERENCES projects(id)
        );
        """
    )
    conn.commit()


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def record_project(conn, analysis_result, evaluation):
    """Insert a project row and return its id."""
    now = _now()
    raw_tasks = analysis_result.get("tasks") or []
    cursor = conn.execute(
        """
        INSERT INTO projects (
            name, funding_status, project_url, raw_tasks,
            decision, decision_reason, funding_amount, has_tier1_vc,
            source_message, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            analysis_result.get("project_name"),
            analysis_result.get("funding_status"),
            analysis_result.get("project_url"),
            json.dumps(raw_tasks, ensure_ascii=False),
            evaluation.get("decision"),
            evaluation.get("reason"),
            evaluation.get("funding_amount"),
            1 if evaluation.get("has_tier1_vc") else 0,
            json.dumps(analysis_result, ensure_ascii=False),
            now,
            now,
        ),
    )
    conn.commit()
    return cursor.lastrowid


def record_execution_run(conn, project_id, executor_result):
    """Insert an execution_run row and return its id."""
    now = _now()
    finished = _now()
    proxy_error = executor_result.get("proxy_error") or executor_result.get("warning")
    cursor = conn.execute(
        """
        INSERT INTO execution_runs (
            project_id, status, opened_url, proxy_used, proxy_error,
            navigation_warning, started_at, finished_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            project_id,
            executor_result.get("status", "unknown"),
            executor_result.get("opened_url"),
            1 if executor_result.get("proxy_used") else 0,
            proxy_error,
            executor_result.get("navigation_warning"),
            now,
            finished,
        ),
    )
    conn.commit()
    return cursor.lastrowid


def record_account_result(conn, run_id, project_id, account, interaction, verification, opened_url):
    """Persist one account result and return the inserted id."""
    now = _now()
    wallet_setup = interaction.get("wallet_setup") or {}
    captcha = (verification.get("captcha") or {})
    otp = (verification.get("email_otp") or {})

    cursor = conn.execute(
        """
        INSERT INTO account_results (
            run_id, project_id, account_id, status,
            proxy_used, proxy_skipped, wallet_key, error, error_screenshot,
            opened_url, clicked_connect, handled_metamask_popup, filled_input,
            clicked_submit, filled_value,
            captcha_status, captcha_mode, captcha_site_key, captcha_url,
            otp_email, otp_code,
            wallet_setup_status, wallet_setup_reason, wallet_setup_screenshot,
            started_at, finished_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            run_id,
            project_id,
            account.get("account_id"),
            account.get("status", "unknown"),
            1 if account.get("proxy_used") else 0,
            1 if account.get("proxy_skipped") else 0,
            account.get("wallet_private_key"),
            account.get("error"),
            account.get("error_screenshot"),
            opened_url,
            1 if interaction.get("clicked_connect") else 0,
            1 if interaction.get("handled_metamask_popup") else 0,
            1 if interaction.get("filled_input") else 0,
            1 if interaction.get("clicked_submit") else 0,
            interaction.get("filled_value"),
            captcha.get("status"),
            captcha.get("mode"),
            captcha.get("site_key"),
            captcha.get("url"),
            otp.get("email_address"),
            otp.get("otp"),
            wallet_setup.get("status"),
            wallet_setup.get("reason"),
            wallet_setup.get("screenshot"),
            now,
            now,
        ),
    )
    conn.commit()
    return cursor.lastrowid


def record_tx_hash(conn, account_result_id, network, tx_hash, direction, amount_raw, status):
    """Store one transaction hash tied to an account result."""
    now = _now()
    conn.execute(
        """
        INSERT INTO tx_hashes (
            account_result_id, network, tx_hash, direction, amount_raw, status, recorded_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (account_result_id, network, tx_hash, direction, amount_raw, status, now),
    )
    conn.commit()


def record_telegram_notification(conn, run_id, project_id, chat_id, text, ok, response_body):
    """Persist a Telegram notification attempt."""
    now = _now()
    conn.execute(
        """
        INSERT INTO telegram_notifications (
            run_id, project_id, chat_id, text, ok, response_body, sent_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (run_id, project_id, chat_id, text, 1 if ok else 0, response_body, now),
    )
    conn.commit()


def query_recent_projects(conn, limit=50):
    """Return recent project summaries as dicts."""
    cursor = conn.execute(
        "SELECT * FROM projects ORDER BY updated_at DESC LIMIT ?",
        (limit,),
    )
    return [dict(row) for row in cursor.fetchall()]


def query_run_accounts(conn, run_id):
    """Return account results for a specific run."""
    cursor = conn.execute(
        "SELECT * FROM account_results WHERE run_id = ? ORDER BY id ASC",
        (run_id,),
    )
    return [dict(row) for row in cursor.fetchall()]


def query_project_runs(conn, project_name):
    """Return runs for a project by exact name match."""
    cursor = conn.execute(
        """
        SELECT r.*
        FROM execution_runs r
        JOIN projects p ON p.id = r.project_id
        WHERE p.name = ?
        ORDER BY r.started_at ASC
        """,
        (project_name,),
    )
    return [dict(row) for row in cursor.fetchall()]


def path_for_db(project_dir=None):
    if project_dir is None:
        return str(Path(DEFAULT_DB_PATH))
    return str(Path(project_dir) / "state" / "airdrop_ledger.db")
