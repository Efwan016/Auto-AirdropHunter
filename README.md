<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12+-blue?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Ollama-Hermes%203-8A2BE2?logo=ollama" alt="Ollama">
  <img src="https://img.shields.io/badge/Telegram-Listener-26A5E4?logo=telegram&logoColor=white" alt="Telegram">
  <img src="https://img.shields.io/badge/CryptoRank-API-00C853?logo=chainlink" alt="CryptoRank">
  <img src="https://img.shields.io/badge/Status-Active-success" alt="Status">
</p>

<h1 align="center">🎯 Scanner Airdrop</h1>

<p align="center">
  <strong>AI-Powered Autonomous Airdrop Screening — 24/7 Telegram Listener + Smart Evaluation</strong>
  <br>
  <sub>Detect. Analyze. Decide. Automate.</sub>
</p>

---

## 📋 Overview

An autonomous AI agent that **listens to Telegram airdrop channels 24/7**, analyzes project quality using **Ollama (Hermes 3)**, enriches data with **CryptoRank API**, and automatically decides which projects are worth pursuing — **all without browser automation**.

> **From $1M → $25K threshold.** Every project with ≥ $25K funding or Tier-1 VC backing gets flagged and logged.

### Flow

```
Telegram Message 📨
     │
     ▼
┌─────────────────────────────────┐
│  Keyword Filter                 │
│  (airdrop / testnet / mint)     │
└─────────────────────────────────┘
     │
     ▼
┌─────────────────────────────────┐
│  Ollama Hermes 3 🧠             │
│  Extract: project_name,         │
│  funding_status, tasks, url     │
└─────────────────────────────────┘
     │
     ▼
┌─────────────────────────────────┐
│  CryptoRank API 📊              │
│  Enrich: funding rounds,        │
│  VC backers, community score    │
└─────────────────────────────────┘
     │
     ▼
┌─────────────────────────────────┐
│  Smart Evaluator 🎯             │
│  GARAP ✅  /  SKIP ❌           │
│  (funding ≥ $25K | Tier-1 VC)  │
└─────────────────────────────────┘
     │
     ├── ✅ GARAP → CSV export + Telegram report
     └── ❌ SKIP  → skip (logged to ledger)
```

---

## ✨ Features

| Feature | Description |
|---|---|
| **🤖 24/7 Telegram Listener** | Always-on monitoring of airdrop channels |
| **🧠 AI Analysis (Local)** | Ollama Hermes 3 — no API costs, fully private |
| **📊 CryptoRank Enrichment** | Real funding data, VC investors, community score |
| **🎯 Smart Decision Engine** | Configurable funding threshold + Tier-1/Tier-2 VC matching |
| **📝 CSV Export** | Auto-saves GARAP projects to `state/garap_projects.csv` |
| **💾 SQLite Ledger** | Full history of every project screened |
| **📲 Telegram Notifications** | Decision reports sent directly to your Telegram |
| **🔄 Cron Auto-Start** | Bot auto-launches on system boot |
| **🔒 Fully Local** | No cloud dependencies, no data leaks |

---

## 🏗️ Architecture

```
📁 ai-agent-airdrop/
├── agent.py              🧠 Main orchestrator (CLI entry point)
├── analyzer.py           🔍 Ollama Hermes 3 integration
├── smart_evaluator.py    🎯 GARAP/SKIP decision engine
├── crypto_rank.py        📊 CryptoRank API client
├── notifier.py           📲 Telegram notification sender
├── ledger.py             💾 SQLite schema & persistence
├── start_live.py         🚀 Daemon launcher (background mode)
│
├── config/
│   ├── accounts.json           🔐 Wallet accounts (KEEP SAFE)
│   ├── telegram_notifier.json  🤖 Bot config
│   └── cryptorank.env          🔑 API key
│
├── state/
│   ├── garap_projects.csv      📋 GARAP project export
│   ├── airdrop_ledger.db       💽 Full screening history
│   └── history.json            📜 Processed project cache
│
└── live_screening.log          📝 Runtime log
```

---

## 🚀 Quick Start

### Prerequisites

```bash
# Python 3.12+
python3 --version

# Ollama with Hermes 3
ollama serve
ollama pull hermes3

# Virtual environment
python3 -m venv .venv
source .venv/bin/activate
pip install telethon
```

### Configuration

**1. Telegram API credentials** (get from [my.telegram.org](https://my.telegram.org/apps)):
```bash
export TELEGRAM_API_ID="your_telegram_api_id"
export TELEGRAM_API_HASH="your_telegram_api_hash"
```

**2. CryptoRank API key** (get from [cryptorank.io](https://cryptorank.io/public-api)):
```bash
echo 'CRYPTORANK_API_KEY="your_key_here"' > config/cryptorank.env
```

**3. Telegram notification bot** (optional — get from [@BotFather](https://t.me/BotFather)):
```json
// config/telegram_notifier.json
{
  "bot_token": "your_bot_token",
  "user_chat_id": "your_chat_id"
}
```

**4. First-time Telegram login:**
```bash
python agent.py --mode live
# You'll be prompted to enter your phone number & OTP (one time only)
# Session saved to airdrop_listener.session
```

---

## 🎮 Usage

### ▶️ Start Bot

**Live mode (24/7 background — jalan terus sampai dimatiin):**
```bash
cd ~/Desktop/ai-agent-airdrop
python start_live.py
```
Bot jalan di background. Output nulis ke `live_screening.log`.

**Live mode langsung di terminal (bisa liat log real-time):**
```bash
python agent.py --mode live
```
Kalau ini, tekan `Ctrl+C` untuk stop.

**Smart mode (one-shot — screening @airdropfind terus selesai):**
```bash
python agent.py --mode smart
```

**Test mode (coba dengan dummy message):**
```bash
python agent.py --mode test
```

---

### ⏹️ Stop Bot

Kalau bot jalan pake `start_live.py` (background):
```bash
pkill -f 'agent.py --mode live'
```

Atau kalau tahu PID-nya:
```bash
kill 63832   # ganti angka sesuai PID yang keluar pas start
```

Cek apakah udah mati:
```bash
ps aux | grep agent.py
```
Kalau gak ada hasil, bot udah mati ✅

---

### 🔄 Auto-Start (Crontab)

Bot otomatis jalan tiap laptop boot lewat crontab.

**Matikan auto-start permanent:**
```bash
crontab -e
# Lalu hapus baris yang ada @reboot ... agent.py
```

Atau:
```bash
crontab -l | grep -v start_live.py | crontab -
```

---

### 📊 Monitoring

```bash
# Live log
tail -f live_screening.log

# Cek apakah bot lagi jalan
ps aux | grep agent.py
# atau
cat /tmp/live_bot.pid && ps -p $(cat /tmp/live_bot.pid) -o cmd --no-headers

# Matiin bot
pkill -f 'agent.py --mode live'
```

---

## ⚙️ Configuration

### Funding Threshold

The GARAP/SKIP threshold is configurable in `smart_evaluator.py`:

```python
_MIN_FUNDING_USD = 25_000  # $25K — adjust as needed
```

Projects with funding ≥ this amount **OR** with Tier-1 VC backing (a16z, Binance Labs, Paradigm, Coinbase Ventures, etc.) are marked **GARAP**.

### Keyword Filter

Edit `agent.py` to change monitored keywords:

```python
KEYWORDS = ("airdrop", "testnet", "mint")
```

### VC Tier Lists

Edit `smart_evaluator.py` to add/remove VCs:

```python
TIER1_VC = (
    "paradigm", "a16z", "binance labs", "coinbase ventures",
    "pantera capital", "multicoin capital", ...
)

TIER2_VC = (
    "hashcash", "spartan group", "amber group",
    "goldman sachs", "jpmorgan", ...
)
```

---

## 📁 Output

### CSV Export (`state/garap_projects.csv`)

Every **GARAP** project is auto-saved with:
- Date, Project name, Funding amount
- VC backers with tier ratings
- Project URL, Confidence score
- Screening reason & source

### SQLite Ledger (`state/airdrop_ledger.db`)

Full screening history with tables:
- `projects` — all screened projects
- `telegram_notifications` — sent reports

```bash
# Query recent screenings
sqlite3 state/airdrop_ledger.db 'SELECT * FROM projects ORDER BY updated_at DESC LIMIT 10;'
```

---

## 🛡️ Security

| Concern | Mitigation |
|---|---|
| 🔑 **API Keys** | Supplied through environment variables or gitignored local config files |
| 👤 **Telegram Session** | Local SQLite session file (gitignored) |
| 💰 **Wallet Keys** | `accounts.json` not used by screening bot |
| 🤖 **AI Privacy** | Fully local Ollama — no data leaves your machine |
| 📡 **Network** | Only outbound: Telegram API + CryptoRank API |

---

## 🧠 Decision Logic

```
GARAP ✅  =  funding ≥ $25K  OR  Tier-1 VC detected
             OR  strong community (CryptoRank score ≥ 0.7)

SKIP ❌   =  Unknown/no funding  AND  no Tier-1 VC
             AND  weak/no community presence
```

**Confidence scoring** (0–100%) factors in:
- Number & tier of VC backers (+12% per match)
- Community score from CryptoRank (+20%)
- Total funding amount (+5–20%)
- Project URL presence (+10%)

---

## 🚦 Roadmap

- [x] Telegram 24/7 listener
- [x] Ollama Hermes 3 integration
- [x] CryptoRank enrichment
- [x] Smart GARAP/SKIP decision engine
- [x] CSV export
- [x] SQLite ledger
- [x] Telegram notifications
- [x] Cron auto-start
- [ ] Multi-channel monitoring
- [ ] Web dashboard
- [ ] Discord integration

---

<p align="center">
  <sub>Built with ❤️ using Python, Ollama, Telethon & CryptoRank</sub>
  <br>
  <sub>Licensed under MIT</sub>
</p>
