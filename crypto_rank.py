"""
CryptoRank API v3 Client
========================
Lookup project funding rounds, VC backers, and community data
via the official CryptoRank API (https://cryptorank.io/public-api).

Usage:
    from crypto_rank import CryptorankClient, set_api_key

    set_api_key("your_key_here")
    client = CryptorankClient()

    result = client.research_project("OrbitLayer")
    print(result["decision"])  # GARAP / SKIP / UNKNOWN
"""

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
# Global API key – set once at startup
# ---------------------------------------------------------------------------

_CRYPTORANK_API_KEY: Optional[str] = None


def set_api_key(key: str) -> None:
    global _CRYPTORANK_API_KEY
    _CRYPTORANK_API_KEY = key.strip()


def get_api_key() -> Optional[str]:
    """Return the CryptoRank API key, checking (in order):
    1. Global ``_CRYPTORANK_API_KEY`` (set via ``set_api_key()``)
    2. ``CRYPTORANK_API_KEY`` environment variable
    3. ``config/cryptorank.env`` file (auto-loaded)
    """
    if _CRYPTORANK_API_KEY:
        return _CRYPTORANK_API_KEY

    env_key = os.environ.get("CRYPTORANK_API_KEY")
    if env_key:
        return env_key

    # Auto-load from config/cryptorank.env (relative to this file)
    env_path = Path(__file__).resolve().parent / "config" / "cryptorank.env"
    if env_path.exists():
        try:
            for line in env_path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line.startswith("CRYPTORANK_API_KEY="):
                    key = line.split("=", 1)[1].strip().strip("\"'")
                    if key:
                        return key
        except Exception:
            pass

    return None


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class CryptorankError(Exception):
    """Raised when the CryptoRank API returns an error or is unreachable."""


class CryptorankRateLimit(CryptorankError):
    """Raised when we hit rate-limiting."""


# ---------------------------------------------------------------------------
# Internal HTTP helper
# ---------------------------------------------------------------------------

_BASE_URL = "https://api.cryptorank.io/v3"
_REQUEST_TIMEOUT = 30


def _api_get(endpoint: str, params: dict | None = None) -> dict:
    """Make an authenticated GET request to the CryptoRank v3 API."""
    api_key = get_api_key()
    if not api_key:
        raise CryptorankError(
            "CRYPTORANK_API_KEY is not set. "
            "Call crypto_rank.set_api_key(...) or set the CRYPTORANK_API_KEY env var."
        )

    url = f"{_BASE_URL}{endpoint}"
    if params:
        # Strip None values
        clean = {k: v for k, v in params.items() if v is not None}
        if clean:
            url = f"{url}?{urllib.parse.urlencode(clean)}"

    req = urllib.request.Request(
        url,
        headers={
            "X-Api-Key": api_key,
            "Accept": "application/json",
        },
        method="GET",
    )

    try:
        with urllib.request.urlopen(req, timeout=_REQUEST_TIMEOUT) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        if exc.code == 429:
            raise CryptorankRateLimit(f"Rate limited: {body}") from exc
        raise CryptorankError(f"HTTP {exc.code}: {body}") from exc
    except urllib.error.URLError as exc:
        raise CryptorankError(f"Connection failed: {exc.reason}") from exc
    except json.JSONDecodeError as exc:
        raise CryptorankError(f"Invalid JSON response: {exc}") from exc


# ---------------------------------------------------------------------------
# Module-level cache for currency list (avoid rate-limit on free plan)
# ---------------------------------------------------------------------------

_currencies_cache: list[dict] | None = None
_currencies_cache_time: float = 0
_CURRENCIES_CACHE_TTL: float = 300  # 5 minutes


def _get_currencies_list() -> list[dict]:
    """Fetch (or return cached) list of all currencies from /currencies/list."""
    global _currencies_cache, _currencies_cache_time

    now = time.time()
    if _currencies_cache is not None and now - _currencies_cache_time < _CURRENCIES_CACHE_TTL:
        return _currencies_cache

    all_data = _api_get("/currencies/list")
    currencies = all_data.get("data") if isinstance(all_data, dict) else (all_data if isinstance(all_data, list) else [])
    _currencies_cache = list(currencies)  # snapshot
    _currencies_cache_time = now
    return _currencies_cache


# ---------------------------------------------------------------------------
# Public API methods
# ---------------------------------------------------------------------------

def search_currencies(query: str, limit: int = 5) -> list[dict]:
    """Search currencies by name or symbol.

    *Priority:* Tries ``/currencies/search?query=...`` first (paid plan).
    *Fallback:* Downloads ``/currencies/list`` and filters client-side
    (works on free/Sandbox plan).

    Returns a list of matching currency objects (each has at least
    ``id``, ``name``, ``symbol`` keys).
    """
    # ── Try dedicated search endpoint first (paid plan) ───────
    try:
        data = _api_get("/currencies/search", {"query": query, "limit": limit})
        items = data.get("data") if isinstance(data, dict) else data
        if isinstance(items, list) and items:
            return items[:limit]
    except CryptorankError:
        pass  # fall through to /currencies/list fallback

    # ── Fallback: download full list (cached) & filter client-side ─
    currencies = _get_currencies_list()

    query_lower = query.lower().strip()
    matches: list[dict] = []
    seen_ids: set = set()

    for c in currencies:
        cid = c.get("id")
        if cid in seen_ids:
            continue
        name = (c.get("name") or "").lower()
        symbol = (c.get("symbol") or "").lower()
        slug = (c.get("slug") or "").lower()

        # Exact match first
        if name == query_lower or symbol == query_lower:
            matches.insert(0, c)
            seen_ids.add(cid)
        # Contains match
        elif query_lower in name or query_lower in symbol or query_lower in slug:
            matches.append(c)
            seen_ids.add(cid)

        if len(matches) >= limit:
            break

    return matches[:limit]


def get_currency_detail(currency_id: int) -> dict:
    """Return full detail for one currency, including links & description."""
    return _api_get(f"/currencies/{currency_id}")


def list_funding_rounds(
    currency_id: int | None = None,
    limit: int = 20,
    offset: int = 0,
) -> list[dict]:
    """Return funding rounds, optionally filtered by currency.

    Each round dict contains: ``id``, ``amount``, ``roundName``,
    ``date``, ``leadInvestors``, ``otherInvestors``, ``currency``.
    """
    params: dict = {"limit": limit, "offset": offset}
    if currency_id is not None:
        params["currencyId"] = currency_id
    data = _api_get("/funding-rounds/list", params)
    if isinstance(data, list):
        return data
    return data.get("data") or data.get("fundingRounds") or []


def get_funding_round_detail(round_id: int) -> dict:
    """Get detail for a single funding round (includes investor breakdown)."""
    return _api_get(f"/funding-rounds/{round_id}")


# ---------------------------------------------------------------------------
# High-level research helpers
# ---------------------------------------------------------------------------

def _parse_funding_usd(amount_raw) -> Optional[float]:
    """Try to extract a USD numeric amount from a funding object."""
    if amount_raw is None:
        return None
    if isinstance(amount_raw, (int, float)):
        return float(amount_raw)
    if isinstance(amount_raw, str):
        cleaned = amount_raw.lower().replace(",", "").replace("$", "").strip()
        try:
            return float(cleaned)
        except ValueError:
            pass
    return None


def research_project(project_name: str) -> dict:
    """High-level research: search → details → funding → community.

    Returns a dict with:
        - ``status``: ``"found"`` | ``"not_found"`` | ``"error"``
        - ``project_name``: the input name
        - ``crypto_rank_name``: matched name on CryptoRank (if found)
        - ``currency_id``: CryptoRank currency ID
        - ``funding_usd``: total known funding in USD (float or None)
        - ``funding_rounds``: list of round summaries
        - ``investors``: list of investor names (tier-1 and tier-2)
        - ``community``: dict with social links if available
        - ``raw``: raw API responses for debugging
    """
    result: dict = {
        "status": "error",
        "project_name": project_name,
        "crypto_rank_name": None,
        "currency_id": None,
        "funding_usd": None,
        "funding_rounds": [],
        "investors": [],
        "community": {},
        "raw": {},
    }

    # 1. Search
    try:
        matches = search_currencies(project_name)
    except CryptorankError as exc:
        result["error"] = str(exc)
        return result

    if not matches:
        result["status"] = "not_found"
        result["error"] = f"No project found matching '{project_name}' on CryptoRank"
        return result

    # Take the best match (first result)
    best = matches[0]
    currency_id = best.get("id")
    result["crypto_rank_name"] = best.get("name")
    result["currency_id"] = currency_id
    result["raw"]["search"] = best

    # 2. Get detail
    try:
        detail_resp = get_currency_detail(currency_id)
        result["raw"]["detail"] = detail_resp
        # Data is nested under response["data"] per API v3
        detail_data = detail_resp.get("data") if isinstance(detail_resp, dict) else detail_resp
        # Extract social links / community from the nested data
        links = {}
        if isinstance(detail_data, dict):
            links = detail_data.get("links") or detail_data.get("social") or {}
        # Normalize link keys
        link_map = {}
        if isinstance(links, dict):
            for k, v in links.items():
                v_str = str(v) if v is not None else None
                kl = k.lower()
                if "website" in kl or "site" in kl:
                    link_map["website"] = v_str
                elif "twitter" in kl or (v_str and "x.com" in v_str) or kl == "x":
                    link_map["twitter"] = v_str
                elif "telegram" in kl:
                    link_map["telegram"] = v_str
                elif "discord" in kl:
                    link_map["discord"] = v_str
        result["community"] = link_map
    except CryptorankError:
        pass  # non-fatal

    # 3. Funding rounds
    try:
        rounds = list_funding_rounds(currency_id=currency_id)
        result["raw"]["funding_rounds"] = rounds
    except CryptorankError:
        rounds = []

    total_funding = 0.0
    seen_investors: set = set()

    for rnd in rounds:
        amount = _parse_funding_usd(rnd.get("amount") or rnd.get("usdAmount"))
        if amount is not None:
            total_funding += amount

        # Collect investors (both lead and other)
        for investor_list_key in ("leadInvestors", "otherInvestors", "investors"):
            for inv in (rnd.get(investor_list_key) or []):
                inv_name = (
                    inv.get("name")
                    or (isinstance(inv, str) and inv)
                    or (inv.get("fund", {}) if isinstance(inv, dict) else {}).get("name")
                )
                if inv_name and inv_name.lower() not in seen_investors:
                    seen_investors.add(inv_name.lower())
                    result["investors"].append(inv_name)

        result["funding_rounds"].append({
            "id": rnd.get("id"),
            "round": rnd.get("roundName") or rnd.get("round"),
            "amount_usd": amount,
            "date": rnd.get("date"),
            "lead_investors": [
                (inv.get("name") if isinstance(inv, dict) else str(inv))
                for inv in (rnd.get("leadInvestors") or [])
            ],
        })

    result["funding_usd"] = total_funding if total_funding > 0 else None
    result["status"] = "found"
    return result


def _escape_md(text: str) -> str:
    """Escape Telegram Markdown special characters."""
    chars = ["_", "*", "[", "]", "(", ")", "~", "`", ">", "#", "+", "=", "|", "{", "}", "!"]
    for ch in chars:
        text = str(text).replace(ch, f"\\{ch}")
    return text


def format_research_report(research: dict) -> str:
    """Pretty-print the research result for terminal / Telegram output."""
    lines = []
    lines.append("🔍 *CryptoRank Research Report*")
    lines.append("")

    if research["status"] == "not_found":
        lines.append(f"⚠️ Project *{_escape_md(research['project_name'])}* tidak ditemukan di CryptoRank.")
        return "\n".join(lines)

    if research["status"] == "error":
        lines.append(f"❌ Gagal research: {_escape_md(str(research.get('error', 'Unknown error')))}")
        return "\n".join(lines)

    name = _escape_md(research.get("crypto_rank_name") or research["project_name"])
    lines.append(f"📌 *Project:* {name}")
    lines.append(f"💰 *Total Funding:* ${research['funding_usd']:,.0f}" if research["funding_usd"] else "💰 *Total Funding:* Unknown")

    # Funding rounds
    if research["funding_rounds"]:
        lines.append("")
        lines.append("*Funding Rounds:*")
        for rnd in research["funding_rounds"]:
            rnd_name = rnd.get("round") or "Round"
            rnd_amount = f"${rnd['amount_usd']:,.0f}" if rnd.get("amount_usd") else "N/A"
            investors = ", ".join(rnd.get("lead_investors") or ["N/A"])
            lines.append(f"  • {rnd_name}: {rnd_amount} (Lead: {investors})")
    else:
        lines.append("")
        lines.append("*Funding Rounds:* No data")

    # Investors
    if research["investors"]:
        lines.append("")
        lines.append(f"*Investors ({len(research['investors'])}):*")
        for inv in research["investors"]:
            lines.append(f"  • {inv}")

    # Community
    comm = research.get("community") or {}
    has_community = any(v for v in comm.values())
    if has_community:
        lines.append("")
        lines.append("*Community:*")
        if comm.get("website"):
            lines.append(f"  • Website: {comm['website']}")
        if comm.get("twitter"):
            lines.append(f"  • Twitter/X: {comm['twitter']}")
        if comm.get("telegram"):
            lines.append(f"  • Telegram: {comm['telegram']}")

    return "\n".join(lines)
