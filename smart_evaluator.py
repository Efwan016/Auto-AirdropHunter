"""
Smart Evaluator — Airdrop project quality assessment.

Enhances the existing evaluation with real-time data from CryptoRank:
funding rounds, VC backers, and community presence.

Flow:
  1. Extract structured data via Ollama (existing analyzer)
  2. Cross-reference project name on CryptoRank
  3. Merge on-chain VC tier matching + CryptoRank investor data
  4. Score & decide GARAP / SKIP
"""

import json
import re
from typing import Optional

from analyzer import analyze_airdrop_text
from crypto_rank import research_project, format_research_report

# ---------------------------------------------------------------------------
# VC Tier lists (kept from original)
# ---------------------------------------------------------------------------

TIER1_VC = (
    "paradigm",
    "a16z crypto",
    "a16z",
    "binance labs",
    "binance",
    "coinbase ventures",
    "coinbase",
    "pantera capital",
    "multicoin capital",
    "polychain capital",
    "sequoia capital",
    "sequoia",
    "animoca brands",
    "dragonfly capital",
    "electric capital",
    "crypto dot com capital",
    "okx ventures",
    "hashkey capital",
    "blockchain.com ventures",
    "consensys",
    "solana foundation",
    "ethereum foundation",
)

TIER2_VC = (
    "hashcash",
    "borch finance",
    "morkie dao",
    "bain capital crypto",
    "defi alliance",
    "web3fund",
    "protofund",
    "skyvision capital",
    "habitats ventures",
    "big brain holdings",
    "spartan group",
    "amber group",
    "coin98",
    "franklin templeton",
    "goldman sachs",
    "jpmorgan",
    "citadel",
    "archetype",
    "borderless capital",
    "daily rounds",
)

_MIN_FUNDING_USD = 25_000


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _extract_funding_number(text: str) -> Optional[float]:
    """Extract a USD funding amount from a string, return float or None."""
    text = text.lower().replace(",", "")
    match = re.search(r"\$([\d.]+)\s*(million|m|billion|b)?", text)
    if not match:
        return None
    number = float(match.group(1))
    suffix = match.group(2)
    if suffix in ("million", "m"):
        number *= 1_000_000
    elif suffix in ("billion", "b"):
        number *= 1_000_000_000
    return number


def _normalize(text: str) -> str:
    return (text or "").strip().lower()


def _match_vc_investors(investor_names: list[str]) -> dict:
    """Cross-reference a list of investor names against tier lists."""
    tier1 = set()
    tier2 = set()
    tier_matches = []

    for name in investor_names:
        normalized = name.strip().lower()
        for vc in TIER1_VC:
            if vc in normalized or normalized in vc:
                tier1.add(vc)
                break
        for vc in TIER2_VC:
            if vc in normalized or normalized in vc:
                tier2.add(vc)
                break

    for vc in sorted(tier1):
        tier_matches.append({"tier": 1, "name": vc})
    for vc in sorted(tier2):
        tier_matches.append({"tier": 2, "name": vc})

    return {
        "has_tier1_vc": bool(tier1),
        "has_tier2_vc": bool(tier2),
        "tier_matches": tier_matches,
        "tier1_names": sorted(tier1),
        "tier2_names": sorted(tier2),
    }


def _estimate_community_score(research: dict) -> float:
    """Score 0-1 based on community/social presence in CryptoRank data."""
    comm = research.get("community") or {}
    score = 0.0
    if comm.get("website"):
        score += 0.25
    if comm.get("twitter"):
        score += 0.25
    if comm.get("telegram"):
        score += 0.20
    if comm.get("discord"):
        score += 0.15
    if research.get("funding_rounds"):
        score += 0.15  # has some funding data = active project
    return round(min(score, 1.0), 2)


# ---------------------------------------------------------------------------
# Main evaluation functions
# ---------------------------------------------------------------------------

def evaluate_project(analysis_result: dict) -> dict:
    """Original evaluation using only the Ollama-extracted text.

    Kept for backward compatibility.  Returns:
        decision, reason, funding_amount, has_tier1_vc, has_tier2_vc, tier_matches
    """
    funding_status = _normalize(analysis_result.get("funding_status"))
    project_name = _normalize(analysis_result.get("project_name"))
    raw_text = " ".join(
        [
            funding_status,
            project_name,
            " ".join(map(str, analysis_result.get("tasks") or [])),
        ]
    )

    tier1_matches = sorted(set(vc for vc in TIER1_VC if vc in raw_text))
    tier2_matches = sorted(set(vc for vc in TIER2_VC if vc in raw_text))
    tier_matches = [{"tier": 1, "name": vc} for vc in tier1_matches] + [{"tier": 2, "name": vc} for vc in tier2_matches]
    has_tier1_vc = bool(tier1_matches)
    has_tier2_vc = bool(tier2_matches)

    funding_amount = _extract_funding_number(funding_status)
    funded_enough = funding_amount is not None and funding_amount >= _MIN_FUNDING_USD

    if funded_enough or has_tier1_vc:
        reason_parts = []
        if has_tier1_vc:
            reason_parts.append(f"Tier-1 VC detected: {', '.join(tier1_matches)}")
        if has_tier2_vc:
            reason_parts.append(f"Tier-2 VC detected: {', '.join(tier2_matches)}")
        if funded_enough:
            reason_parts.append(f"Funding=${funding_amount:,.0f}")
        return {
            "decision": "GARAP",
            "reason": " | ".join(reason_parts) or "Meets criteria",
            "funding_amount": funding_amount,
            "has_tier1_vc": has_tier1_vc,
            "has_tier2_vc": has_tier2_vc,
            "tier_matches": tier_matches,
        }

    if funding_amount is not None:
        return {
            "decision": "SKIP",
            "reason": f"Funding=${funding_amount:,.0f}; below ${_MIN_FUNDING_USD:,.0f} threshold",
            "funding_amount": funding_amount,
            "has_tier1_vc": False,
            "has_tier2_vc": False,
            "tier_matches": [],
        }

    return {
        "decision": "SKIP",
        "reason": "Unknown funding status",
        "funding_amount": None,
        "has_tier1_vc": False,
        "has_tier2_vc": False,
        "tier_matches": [],
    }


def evaluate_with_cryptorank(analysis_result: dict) -> dict:
    """Enhanced evaluation that also queries CryptoRank for real data.

    Returns the same shape as evaluate_project plus:
        - ``crypto_rank_research``: raw research result
        - ``crypto_rank_report``: pretty-printed report
        - ``community_score``: 0-1 score
        - ``evaluation_source``: ``"cryptorank"`` | ``"fallback"``
    """
    project_name = analysis_result.get("project_name", "Unknown")
    base_eval = evaluate_project(analysis_result)

    # Try to enrich with CryptoRank
    try:
        research = research_project(project_name)
    except Exception as exc:
        # Fall back to original evaluation
        base_eval["crypto_rank_research"] = {"status": "error", "error": str(exc)}
        base_eval["crypto_rank_report"] = f"❌ CryptoRank error: {exc}"
        base_eval["community_score"] = 0.0
        base_eval["evaluation_source"] = "fallback"
        return base_eval

    base_eval["crypto_rank_research"] = research
    base_eval["crypto_rank_report"] = format_research_report(research)

    if research["status"] != "found":
        # Project not on CryptoRank – rely on base evaluation only
        base_eval["community_score"] = 0.0
        base_eval["evaluation_source"] = "ollama_only"
        return base_eval

    # ── Merge CryptoRank data ──────────────────────────────────────

    # 1. Use real funding if ours was uncertain
    cr_funding = research.get("funding_usd")
    if base_eval["funding_amount"] is None and cr_funding:
        base_eval["funding_amount"] = cr_funding
        base_eval["funding_source"] = "cryptorank"

    # 2. Cross-reference CryptoRank investors with tier lists
    cr_investors = research.get("investors") or []
    vc_info = _match_vc_investors(cr_investors)
    if vc_info["tier_matches"]:
        # Merge – prefer CryptoRank investor data over text-scraped
        base_eval["has_tier1_vc"] = base_eval["has_tier1_vc"] or vc_info["has_tier1_vc"]
        base_eval["has_tier2_vc"] = base_eval["has_tier2_vc"] or vc_info["has_tier2_vc"]
        # Merge tier matches (avoid duplicates)
        existing_names = {m["name"] for m in base_eval.get("tier_matches", [])}
        for tm in vc_info["tier_matches"]:
            if tm["name"] not in existing_names:
                base_eval.setdefault("tier_matches", []).append(tm)
                existing_names.add(tm["name"])

    # 3. Community score
    community_score = _estimate_community_score(research)
    base_eval["community_score"] = community_score

    # 4. Re-evaluate decision with enriched data
    funding = base_eval.get("funding_amount")
    funded_enough = funding is not None and funding >= _MIN_FUNDING_USD
    has_tier1 = base_eval.get("has_tier1_vc", False)

    if funded_enough or has_tier1:
        reason_parts = []
        if has_tier1:
            names = vc_info.get("tier1_names") or [m["name"] for m in base_eval.get("tier_matches", []) if m.get("tier") == 1]
            if names:
                reason_parts.append(f"Tier-1 VC (CryptoRank): {', '.join(names)}")
        if base_eval.get("has_tier2_vc"):
            names = vc_info.get("tier2_names") or [m["name"] for m in base_eval.get("tier_matches", []) if m.get("tier") == 2]
            if names:
                reason_parts.append(f"Tier-2 VC (CryptoRank): {', '.join(names)}")
        if funded_enough:
            reason_parts.append(f"Funding=${funding:,.0f}")
        if community_score >= 0.4:
            reason_parts.append(f"Community score={community_score:.0%}")
        base_eval["decision"] = "GARAP"
        base_eval["reason"] = " | ".join(reason_parts) if reason_parts else "CryptoRank: meets criteria"
    elif base_eval["decision"] == "SKIP" and community_score >= 0.7:
        # Strong community but no funding data? Still worth a look
        base_eval["decision"] = "GARAP"
        base_eval["reason"] = f"Strong community (score={community_score:.0%}) despite uncertain funding"
    else:
        base_eval["decision"] = "SKIP"
        parts = []
        if funding is not None and funding < _MIN_FUNDING_USD:
            parts.append(f"Funding=${funding:,.0f} < ${_MIN_FUNDING_USD:,.0f} min")
        else:
            parts.append("No significant funding or tier-1 VCs found on CryptoRank")
        if community_score < 0.3:
            parts.append("Weak community presence")
        base_eval["reason"] = " | ".join(parts)

    base_eval["evaluation_source"] = "cryptorank"
    return base_eval


# ---------------------------------------------------------------------------
# Confidence scoring (enhanced)
# ---------------------------------------------------------------------------

def estimate_execution_confidence(evaluation: dict) -> float:
    """Return a 0-1 confidence score.

    Incorporates CryptoRank data if available (community score, real funding).
    """
    analysis = evaluation.get("analysis") or {}
    tier_matches = evaluation.get("tier_matches") or []
    funding = evaluation.get("funding_amount") or 0
    project_url = bool(analysis.get("project_url"))
    community_score = evaluation.get("community_score", 0.0)

    evidence = 0.0
    evidence += min(len(tier_matches), 5) * 0.12
    evidence += community_score * 0.20

    if funding >= 15_000_000:
        evidence += 0.20
    elif funding >= 5_000_000:
        evidence += 0.15
    elif funding >= 1_000_000:
        evidence += 0.10
    elif funding > 0:
        evidence += 0.05

    evidence += 0.10 if project_url else 0.0

    # Bonus for having both funding AND community
    if funding and community_score >= 0.5:
        evidence += 0.08

    score = max(0.0, min(1.0, evidence))
    return round(score, 4)


# ---------------------------------------------------------------------------
# High-level wrappers
# ---------------------------------------------------------------------------

def format_smart_evaluation(evaluation):
    score = estimate_execution_confidence(evaluation)
    payload = dict(evaluation or {})
    payload["execution_confidence"] = score
    return json.dumps(payload, indent=2, ensure_ascii=False)


def should_execute(airdrop_text: str, use_cryptorank: bool = True) -> dict:
    """Convenience wrapper: analyze text, then evaluate (optionally with CryptoRank)."""
    analysis = analyze_airdrop_text(airdrop_text)
    if "error" in analysis:
        return {
            "decision": "SKIP",
            "reason": f"Analyzer error: {analysis.get('error')}",
            "funding_amount": None,
            "has_tier1_vc": False,
            "has_tier2_vc": False,
            "tier_matches": [],
            "analysis": analysis,
        }

    if use_cryptorank:
        evaluation = evaluate_with_cryptorank(analysis)
    else:
        evaluation = evaluate_project(analysis)
    evaluation["analysis"] = analysis
    return evaluation


def is_good_project(evaluation: dict) -> bool:
    return evaluation.get("decision") == "GARAP"


def format_decision_summary(evaluation: dict) -> str:
    """Build a human-readable decision summary for Telegram / console."""
    analysis = evaluation.get("analysis") or {}
    project_name = analysis.get("project_name", "Unknown")
    decision = evaluation.get("decision", "SKIP")
    reason = evaluation.get("reason", "No reason")
    confidence = estimate_execution_confidence(evaluation)

    lines = [
        "📋 *Airdrop Decision Report*",
        "",
        f"📌 *Project:* {project_name}",
        f"🎯 *Decision:* {'✅ GARAP' if decision == 'GARAP' else '❌ SKIP'}",
        f"📊 *Confidence:* {confidence:.0%}",
        f"💡 *Reason:* {reason}",
    ]

    # Add CryptoRank report if present
    if evaluation.get("crypto_rank_report"):
        lines.append("")
        lines.append(evaluation["crypto_rank_report"])

    # Community score
    cs = evaluation.get("community_score")
    if cs is not None:
        lines.append("")
        lines.append(f"👥 *Community Score:* {cs:.0%}")

    # Funding
    funding = evaluation.get("funding_amount")
    if funding is not None:
        lines.append(f"💰 *Funding:* ${funding:,.0f}")

    # VC matches
    tier_matches = evaluation.get("tier_matches") or []
    if tier_matches:
        lines.append("")
        lines.append("*VC Backers:*")
        for m in tier_matches:
            tier_label = "Tier-1" if m.get("tier") == 1 else "Tier-2"
            lines.append(f"  • {m['name']} ({tier_label})")

    return "\n".join(lines)
