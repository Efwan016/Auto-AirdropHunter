# COMING SOON!!

# 🤖 Auto-Airdrop Hunter

> Autonomous multi-account airdrop hunter with Telegram listening, smart evaluation, browser automation, and execution ledger.

![Python](https://img.shields.io/badge/Python-3.12-blue?logo=python)
![Playwright](https://img.shields.io/badge/Playwright-Automation-2ea44f?logo=microsoft)
![Telegram](https://img.shields.io/badge/Telegram-Live%20Listener-26A5E4?logo=telegram)
![Status](https://img.shields.io/badge/Status-Milestone%202--3-brightgreen)

---

## ✨ Features

- `listener.py` — live Telegram listener for `airdrop`, `testnet`, `mint` keywords
- Smart evaluator — funding + backer analysis with tiered VC scoring
- Multi-account executor — 3 Brave profiles with isolated MetaMask
- Ledger system — SQLite execution record with project + account + tx tracking
- Telegram notification — sends execution summary on success
- Email handler — OTP fetch + captcha bypass simulation
- Retry + lock-safe DB writes — stable on multi-account runtime

---

## 🗂️ Architecture

```text
Telegram Messages
   │
   ▼ listener.py
   Keyword filter → Smart Evaluator → Ledger record
   ├─ good ✅ → executor.py (multi-account)
   │        ├─ Playwright + Brave + MetaMask
   │        ├─ Captcha / OTP bypass tools
   │        └─ Ledger + Telegram notifier
   └─ bad ❌ → skip
```

---

## ⚙️ Setup

```bash
# 1. Create venv
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. Configure accounts
cp accounts.example.json accounts.json
# Fill wallet keys, emails, and optional proxy per account

# 3. Configure Telegram notifier
cp telegram_notifier.example.json telegram_notifier.json
# Fill bot_token + user_chat_id

# 4. Ensure Ollama is running for AI analysis
ollama serve
ollama pull hermes3

# 5. Run listener
.venv/bin/python listener.py
```

---

## 📁 Project Structure

| File | Role |
|---|---|
| `listener.py` | Telegram message listener + keyword filter |
| `executor.py` | Playwright browser automation for airdrop tasks |
| `smart_evaluator.py` | Funding + VC scoring + project decision |
| `analyzer.py` | Ollama hermes3 parser for airdrop text |
| `ledger.py` | SQLite schema + execution persistence |
| `notifier.py` | Telegram report delivery |
| `email_handler.py` | OTP read + email interpolation |
| `bypass_tools.py` | Captcha / verification simulation |
| `accounts.json` | Multi-account secrets and proxy config |
| `telegram_notifier.json` | Bot token + chat ID |

---

## 🚦 Milestones

| Milestone | Description | Status |
|---|---|---|
| 1 | Single account + airdrop flow | ✅ Done |
| 2 | Multi-account + proxy + captcha/OTP bypass | 🔄 In progress |
| 3 | Telegram reporting + ledger hardening | 🔄 In progress |
| 4 | Full autonomous deployment | ⏳ Pending |

---

## 🎯 Quick Test

```bash
# Send a test airdrop alert to your Telegram group
.venv/bin/python _send_trigger.py
```

Expected flow:
1. Listener prints the incoming message
2. Smart evaluator scores the project
3. Ledger syncs evaluation
4. Executor opens the project URL in Brave
5. Telegram notification sent

---

## 🛡️ Security Notes

- `accounts.json` contains real wallet private keys — do not commit to git
- Use `.gitignore` for secrets and browser profile data
- SQLite ledger is local-only; no external telemetry except Telegram bot API
- OAuth/OTP flow uses real email credentials — secure storage recommended

---

## 📊 Monitoring

```bash
# Tail live listener output
tail -f listener_run.log

# Query execution history
sqlite3 airdrop_ledger.db 'SELECT * FROM projects ORDER BY updated_at DESC LIMIT 10;'

# View recent execution runs
sqlite3 airdrop_ledger.db 'SELECT r.*, p.name FROM execution_runs r JOIN projects p ON p.id=r.project_id ORDER BY r.started_at DESC LIMIT 5;'
```

---

## 🧩 Known Issues & Fixes

- **`database is locked`** — solved with WAL mode + busy timeout + serialized ledger writes
- **Telegram session lock** — use `PRAGMA journal_mode=WAL` on session DB
- **Brave profile conflict** — each account uses isolated browser profile directory
- **Captcha hard blocks** — ensure `simulasi_telegram.txt` fallback exists for demo mode

---

## 🤝 Contributing

PRs welcome. Keep commits small and test with `_send_trigger.py` before opening.

---

<!-- Built with Hermes Agent + Playwright + Telethon -->
# Auto-AirdropHunter
