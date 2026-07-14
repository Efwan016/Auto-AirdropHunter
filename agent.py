"""
Scanner Airdrop — Telegram Listener + Smart Evaluation Only
============================================================
Flow: Telegram listener → Ollama analysis → CryptoRank research → Smart Evaluation
      → Decision report → Telegram notification (NO browser execution)

Usage:
    python agent.py                  # Live mode (always-on Telegram listener)
    python agent.py --mode live     # Always-on Telegram listener
    python agent.py --mode smart     # One-shot screening of @airdropfind
    python agent.py --mode test     # Test with dummy message

Environment:
    CRYPTORANK_API_KEY       – CryptoRank API key (for funding & community enrichment)
    TELEGRAM_API_ID          – API ID from my.telegram.org
    TELEGRAM_API_HASH        – API hash from my.telegram.org
    TELEGRAM_BOT_TOKEN       – Bot token for Telegram notifications
    TELEGRAM_USER_CHAT_ID    – Your Telegram chat ID
"""

import argparse
import asyncio
import csv
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

from analyzer import analyze_airdrop_text
from crypto_rank import set_api_key as set_cryptorank_key, get_api_key
from ledger import (
    ensure_schema,
    record_project,
)
from notifier import send_telegram_message, load_notifier_settings
from smart_evaluator import (
    estimate_execution_confidence,
    is_good_project,
    should_execute,
    format_smart_evaluation,
    format_decision_summary,
)
from telethon import TelegramClient, events

# ── Constants ──────────────────────────────────────────────────────────────

ROOT = Path(__file__).resolve().parent
DEFAULT_LEDGER_PATH = ROOT / "state" / "airdrop_ledger.db"
HISTORY_PATH = ROOT / "state" / "history.json"
TELEGRAM_API_ID = int(os.environ.get("TELEGRAM_API_ID", "0"))
TELEGRAM_API_HASH = os.environ.get("TELEGRAM_API_HASH", "")
TELEGRAM_SESSION_NAME = str(ROOT / "airdrop_listener")
KEYWORDS = ("airdrop", "testnet", "mint")
SQLITE_TIMEOUT_SECONDS = 10


def _telegram_api_is_configured():
    """Return whether the Telegram application credentials are available."""
    if TELEGRAM_API_ID and TELEGRAM_API_HASH:
        return True
    print(
        "⚠️  Telegram API credentials are not set. Export TELEGRAM_API_ID and "
        "TELEGRAM_API_HASH before using live or smart mode."
    )
    return False

# ── CSV export ──────────────────────────────────────────────────────────────

CSV_PATH = ROOT / "state" / "garap_projects.csv"
CSV_HEADER = ["Date", "Project", "Funding", "VC Backers", "URL", "Confidence", "Reason", "Source"]


def _ensure_csv():
    """Create CSV with header if it doesn't exist yet."""
    if not CSV_PATH.exists():
        CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(str(CSV_PATH), "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(CSV_HEADER)
        print(f"    [CSV] Created: {CSV_PATH}")


def _append_garap_to_csv(project_name, analysis, evaluation, source_name="Telegram"):
    """Append a GARAP project row to the CSV."""
    _ensure_csv()

    tier_matches = evaluation.get("tier_matches") or []
    vc_names = "; ".join(
        f"{m['name']} (T{m.get('tier')})" for m in tier_matches
    )

    row = [
        time.strftime("%Y-%m-%d %H:%M"),
        project_name,
        f"${evaluation.get('funding_amount', 0):,.0f}" if evaluation.get("funding_amount") else "Unknown",
        vc_names or "-",
        analysis.get("project_url", "") or "-",
        f"{estimate_execution_confidence(evaluation):.0%}",
        (evaluation.get("reason") or "")[:120],
        source_name,
    ]

    try:
        with open(str(CSV_PATH), "a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(row)
        print(f"    [CSV] ✅ Saved '{project_name}' to {CSV_PATH.name}")
    except Exception as exc:
        print(f"    [CSV] ⚠️  Error: {exc}")

# ── SQLite helpers ─────────────────────────────────────────────────────────

def _get_sqlite_connection():
    conn = sqlite3.connect(str(DEFAULT_LEDGER_PATH), timeout=SQLITE_TIMEOUT_SECONDS)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


def _ensure_schema_once():
    conn = _get_sqlite_connection()
    try:
        ensure_schema(conn)
    finally:
        conn.close()


# ── History helpers ────────────────────────────────────────────────────────

def _ensure_history():
    if not HISTORY_PATH.exists():
        HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
        HISTORY_PATH.write_text(json.dumps({"processed_projects": []}, indent=2), encoding="utf-8")


def load_history():
    _ensure_history()
    try:
        data = json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, FileNotFoundError):
        data = {"processed_projects": []}
    if isinstance(data, list):
        return {"processed_projects": data}
    data.setdefault("processed_projects", [])
    return data


def is_project_processed(project_name):
    history = load_history()
    normalized = project_name.strip().lower()
    for item in history.get("processed_projects", []):
        known = item if isinstance(item, str) else item.get("project_name", "")
        if known.strip().lower() == normalized:
            return True
    return False


def _is_processed_today(project_name):
    today = time.strftime("%Y-%m-%d")
    history = load_history()
    norm = project_name.strip().lower()
    for item in history.get("processed_projects", []):
        if isinstance(item, dict):
            known_name = item.get("project_name", "")
            known_date = (item.get("processed_at") or "").split(" ")[0]
            if known_name.strip().lower() == norm and known_date == today:
                return True
    return False


def save_project_to_history(project_name):
    if is_project_processed(project_name):
        return
    history = load_history()
    history["processed_projects"].append({
        "project_name": project_name,
        "processed_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    })
    HISTORY_PATH.write_text(json.dumps(history, indent=2, ensure_ascii=False), encoding="utf-8")


def _get_processed_today_count():
    today = time.strftime("%Y-%m-%d")
    history = load_history()
    count = 0
    for item in history.get("processed_projects", []):
        if isinstance(item, dict):
            item_date = (item.get("processed_at") or "").split(" ")[0]
            if item_date == today:
                count += 1
    return count


def print_message(message, source_name="Crypto Airdrop Finder", mode_label="TELEGRAM LIVE MODE"):
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    border = "=" * 72
    print(border)
    print(mode_label)
    print(border)
    print(f"Incoming message from: {source_name}")
    print(f"Received at: {timestamp}")
    print("-" * 72)
    print(message if message else "[Empty message]")
    print(border)


def message_has_keyword(message):
    return any(kw in message.lower() for kw in KEYWORDS)


# ── Telegram notification helpers ─────────────────────────────────────────

def _send_decision_report(evaluation):
    bot_token, chat_id = load_notifier_settings()
    if not bot_token or not chat_id:
        return False
    summary = format_decision_summary(evaluation)
    return send_telegram_message(bot_token, chat_id, summary)


# ── Core screening pipeline ───────────────────────────────────────────────

def process_airdrop_message(message, source_name="Telegram"):
    """
    Screening-only pipeline:
    1. Analyze with Ollama
    2. Evaluate with CryptoRank
    3. Report decision via Telegram
    4. Persist to ledger
    (NO browser execution)
    """
    print("\n" + "=" * 72)
    print(f"📨 SCREENING from: {source_name}")
    print("=" * 72)
    print(message[:500] + ("…" if len(message) > 500 else ""))
    print("=" * 72)

    # ── Step 1: Analyze with Ollama ──────────────────────────────────
    print("\n[1/3] 🔍 Analyzing with Ollama (Hermes 3)...")
    analysis = analyze_airdrop_text(message)
    if "error" in analysis:
        print(f"    ❌ Analyzer error: {analysis['error']}")
        return {"status": "error", "project_name": "Unknown", "decision": None}
    project_name = analysis.get("project_name", "Unknown Project")
    print(f"    ✅ Project: {project_name}")

    # ── Step 1b: Check if already processed today ────────────────────
    if _is_processed_today(project_name):
        print(f"    ⏭️  '{project_name}' already processed today.")
        return {"status": "skipped", "project_name": project_name, "decision": "SKIP"}

    # ── Step 2: Evaluate with CryptoRank enrichment ──────────────────
    print("\n[2/3] 📊 Evaluating (CryptoRank + Smart Evaluator)...")
    try:
        evaluation = should_execute(message, use_cryptorank=True)
    except Exception as exc:
        print(f"    ⚠️  CryptoRank error: {exc}. Falling back to Ollama-only...")
        evaluation = should_execute(message, use_cryptorank=False)

    print(format_smart_evaluation(evaluation))
    print()

    # ── Step 3: Report decision ──────────────────────────────────────
    print("\n[3/3] 📋 Reporting decision...")
    decision = evaluation.get("decision", "SKIP")
    reason = evaluation.get("reason", "No reason")
    confidence = estimate_execution_confidence(evaluation)
    print(f"    🎯 Decision: {'✅ GARAP' if decision == 'GARAP' else '❌ SKIP'}")
    print(f"    📊 Confidence: {confidence:.0%}")
    print(f"    💡 Reason: {reason}")
    _send_decision_report(evaluation)

    # Persist to ledger
    try:
        conn = _get_sqlite_connection()
        try:
            record_project(conn, analysis, evaluation)
            conn.commit()
            print(f"    [LEDGER] Synced evaluation")
        finally:
            conn.close()
    except Exception as exc:
        print(f"    [WARNING] Ledger sync: {exc}")

    if is_good_project(evaluation):
        save_project_to_history(project_name)
        _append_garap_to_csv(project_name, analysis, evaluation, source_name)
        print(f"\n✅ '{project_name}' — GARAP. Disimpan ke history & CSV.\n")
    else:
        print(f"\n⏭️  '{project_name}' — SKIP.\n")

    return {"status": "completed", "project_name": project_name, "decision": decision}


# ── Live mode (always-on listener) ─────────────────────────────────────────

def run_live():
    """Always-on Telegram listener — screening only."""
    if not _telegram_api_is_configured():
        return
    _ensure_schema_once()
    _ensure_history()

    api_key = get_api_key()
    if api_key:
        set_cryptorank_key(api_key)
        print("✅ CryptoRank: API key detected")
    else:
        print("⚠️  CRYPTORANK_API_KEY not set. Evaluation without CryptoRank.")

    client = TelegramClient(TELEGRAM_SESSION_NAME, TELEGRAM_API_ID, TELEGRAM_API_HASH)

    @client.on(events.NewMessage)
    async def handle_new_message(event):
        message = event.raw_text or ""
        if not message.strip():
            return
        chat = await event.get_chat()
        source_name = getattr(chat, "title", None) or getattr(chat, "username", None) or "Telegram"
        if not message_has_keyword(message):
            return
        print_message(message, source_name=source_name, mode_label="TELEGRAM LIVE MODE")
        await asyncio.to_thread(process_airdrop_message, message, source_name)

    try:
        print("\n" + "=" * 72)
        print("🤖 AUTO-AIRDROP SCREENING AGENT — LIVE MODE")
        print("=" * 72)
        print(f"   🔑 Keywords: {', '.join(KEYWORDS)}")
        print("   Press Ctrl+C to stop.")
        print("=" * 72)

        client.start()
        print("\n✅ Telegram client connected. Waiting for messages...\n")
        client.run_until_disconnected()
    except KeyboardInterrupt:
        print("\n⏹️  Stopped by user.")
    except Exception as exc:
        print(f"\n❌ Error: {exc}")
        raise


# ── Smart mode (one-shot screening) ────────────────────────────────────────

def run_smart():
    """One-shot: screen @airdropfind for new airdrops."""
    print("\n" + "=" * 72)
    print("🤖 AUTO-AIRDROP SCREENING AGENT — SMART MODE")
    print(f"   {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 72)

    if not _telegram_api_is_configured():
        return

    _ensure_schema_once()
    _ensure_history()

    api_key = get_api_key()
    if api_key:
        set_cryptorank_key(api_key)
        print("✅ CryptoRank: API key detected")
    else:
        print("⚠️  CRYPTORANK_API_KEY not set.")

    print("\n📡 Screening @airdropfind...")
    session_file = ROOT / "airdrop_listener.session"
    if not session_file.exists():
        print("   ⚠️  Telegram session not found. Run --mode live first.")
    else:
        results = _fetch_and_process_channel_messages()
        garap = sum(1 for r in results if r.get("decision") == "GARAP")
        skip = sum(1 for r in results if r.get("decision") == "SKIP")
        print(f"\n📊 Screening: {garap} GARAP, {skip} SKIP")

    total = _get_processed_today_count()
    print(f"\n📊 Processed: {total} projects today.")
    print("=" * 72)


def _fetch_and_process_channel_messages():
    """Fetch recent messages from monitored Telegram channels (screening only)."""
    results = []
    try:
        from telethon import TelegramClient, errors as tel_errors
    except ImportError:
        print("    ⚠️  Telethon not installed.")
        return []

    async def _fetch():
        client = TelegramClient(TELEGRAM_SESSION_NAME, TELEGRAM_API_ID, TELEGRAM_API_HASH)
        await client.start()
        me = await client.get_me()
        print(f"    ✅ Logged in as: {me.first_name or 'Unknown'}")

        channels = {"@airdropfind": "Airdrop Finder"}
        for username, display_name in channels.items():
            print(f"\n    📡 Reading from {display_name}...")
            try:
                entity = await client.get_entity(username)
                async for msg in client.iter_messages(entity, limit=100):
                    text = msg.raw_text or ""
                    if not text.strip() or not message_has_keyword(text):
                        continue
                    print(f"\n    📨 Keyword match from {display_name}")
                    r = await asyncio.to_thread(process_airdrop_message, text, display_name)
                    results.append(r or {})
            except tel_errors.rpcerrorlist.UsernameNotOccupiedError:
                print(f"    ⚠️  {username} not found.")
            except tel_errors.FloodWaitError as fw:
                print(f"    ⏳ Flood wait {fw.seconds}s. Skip.")
            except Exception as exc:
                print(f"    ⚠️  Error: {exc}")
        await client.disconnect()

    try:
        asyncio.run(_fetch())
    except Exception as exc:
        print(f"    ❌ Telethon error: {exc}")
    return results


# ── CLI entry point ────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Scanner Airdrop — Telegram monitoring + smart evaluation (no browser)")
    parser.add_argument("--mode", "-m", choices=["live", "smart", "test"], default="live",
                        help="live = always-on listener (default), smart = one-shot screening, test = dummy test")
    parser.add_argument("--message", help="Custom airdrop message (test mode)")
    args = parser.parse_args()

    if args.mode == "live":
        run_live()
    elif args.mode == "smart":
        run_smart()
    elif args.mode == "test":
        msg = args.message or (
            "Project: OrbitLayer Testnet\n"
            "Funding: $8,500,000\n"
            "Backers: Coinbase Ventures, Animoca Brands\n\n"
            "Tasks:\n"
            "- Connect wallet to https://orbitlayer.example/testnet\n"
            "- Claim faucet token\n"
            "- Execute swap\n"
        )
        _ensure_schema_once()
        _ensure_history()
        process_airdrop_message(msg, "Test")


if __name__ == "__main__":
    main()
