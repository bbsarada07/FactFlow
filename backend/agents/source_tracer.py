"""Agent 2 — Source Tracer (Nano + Google Fact Check + Bing News + Google News + GDELT + NewsAPI + DuckDuckGo).

Gathers evidence with spelling/transliteration query variants, assigns credibility tiers
from the config allow-lists (never from the model), asks the Nano model to judge
relevance/stance of each item, and produces a preliminary verdict. Kept evidence gets IDs
S1..Sn that every later agent must cite. Provider failures are recorded for the evidence gaps.
"""
import asyncio
import re
import time
from collections import OrderedDict
from datetime import date, timedelta

from agents.context import (
    HONESTY_RULE,
    UNTRUSTED_NOTICE,
    VERDICTS,
    AgentOutput,
    PipelineContext,
    clamp,
    norm_verdict,
    str_list,
)
from agents.grounding import assign_refs, remap_candidate_citations
from agents.query_variants import expand_queries, gdelt_query, keyword_query, variant_queries
from loguru import logger

from config import settings
from models.groq_client import LLMJSONError, call_judge
from database import connection
from services.factcheck_service import search_factchecks
from services.news_service import (
    failure_reason,
    record_failure,
    search_bing_news,
    search_duckduckgo,
    search_gdelt,
    search_google_news,
    search_newsapi,
)
from services.tiers import TIER_SCORE, domain_of, tier_for
from shield.kb.retrieve import retrieve

MAX_CANDIDATES = 12  # each candidate costs tokens in the judgement call; 12 keeps it within free-tier limits
# Fact-checks are supplementary evidence: at most this many of the candidates, so news coverage is always judged too.
MAX_FACTCHECK_CANDIDATES = 5

# Searches that answered, reused for SEARCH_CACHE_HOURS: the same claim gets the same evidence (and so the same
# verdict) instead of whatever a rate-limited provider happens to return later in the day.
_CACHE: "OrderedDict[tuple, tuple[float, list[dict]]]" = OrderedDict()
_CACHE_MAX = 500


def clear_search_cache() -> None:
    _CACHE.clear()


def _cache_get(key: tuple) -> list[dict] | None:
    hit = _CACHE.get(key)
    if hit is None or time.monotonic() - hit[0] > settings.SEARCH_CACHE_HOURS * 3600:
        _CACHE.pop(key, None)
        return None
    _CACHE.move_to_end(key)
    return [dict(r) for r in hit[1]]


def _cache_put(key: tuple, rows: list[dict]) -> None:
    _CACHE[key] = (time.monotonic(), [dict(r) for r in rows])
    _CACHE.move_to_end(key)
    while len(_CACHE) > _CACHE_MAX:
        _CACHE.popitem(last=False)
_YEAR = re.compile(r"\b(19\d{2}|20\d{2})\b")

SYSTEM = """You are the Source Tracer agent of FactFlow, a misinformation forensics system.
You judge evidence against a claim with the rigour of a professional fact-checker.
""" + HONESTY_RULE + "\n" + UNTRUSTED_NOTICE

PROMPT = """Today's date: {today}
CLAIM: {claim}
Claim type: {claim_type} | Satire signals: {satire}

EVIDENCE (numbered):
{evidence}

Tasks:
1. For every evidence item, rate "relevance" (0.0-1.0) and "stance" toward the claim:
   SUPPORTS = the source shows the claim is true; REFUTES = the source shows the claim is false; NEUTRAL = neither.
   Judge stance against the CLAIM as written, not against the rumour in general.
   Relevance means "useful for judging this claim": 0.9+ addresses this exact claim; 0.6-0.8 debunks or reports the same rumour, a close variant of it, or its central premise (e.g. a fact-check of earlier child-kidnapping rumours is relevant to a new child-kidnapping forward); 0.3-0.5 related background; below 0.3 unrelated.
   An official statement, ruling, data release or news report that settles the claim's core assertion is highly relevant (0.8+) even if it never mentions the rumour: "RBI says all Rs 10 coins are valid legal tender" REFUTES "RBI will ban Rs 10 coins"; reports of the event happening SUPPORT a claim that it happened.
   A fact-check of a DIFFERENT rumour on the same topic (for example a fake rule about the same banknote) is NEUTRAL toward this claim, not REFUTES.
   If the claim is too vague to check (no specific event, place, date, person or figure that a source could confirm or deny, e.g. "banks may close soon", "something big will happen"), the verdict is UNVERIFIED even if loosely related news exists, and such news is NEUTRAL.
2. Reach a preliminary verdict: one of {verdicts}.
   - FALSE: the core claim is wrong. TRUE: accurate. MISLEADING: real elements but distorted, out of context, exaggerated, or old media presented as new.
   - UNVERIFIED: no reliable evidence either way (typical for brand-new events with no coverage). SATIRE: obviously a joke or parody.
   - Base the verdict only on the evidence listed. If it is thin, return UNVERIFIED and say what is missing rather than relying on memory.
   - Never claim that an authority or outlet did NOT say something unless an evidence item shows that.
3. "confidence": probability (0.0-1.0) that your verdict is correct. Be calibrated: few relevant sources means lower confidence.
4. "contradictions_found": specific contradictions between the claim and the evidence (empty list if none).
   "missing_context": context needed to decide that the evidence does NOT provide (empty list if the evidence is sufficient).
   "evidence_gaps": short phrases naming what is missing, e.g. "no primary source found", "image origin unknown".
5. Citations: end every factual sentence in "summary", "reasoning" and "fact" with the number(s) of the evidence item(s) that support it in square brackets, e.g. [2] or [2, 5].

Return JSON:
{{"assessments": [{{"i": 1, "relevance": 0.0, "stance": "NEUTRAL"}}],
 "verdict": "...", "confidence": 0.0,
 "summary": "2-3 sentences explaining the verdict, each citing evidence numbers",
 "reasoning": ["3-5 short reasoning steps, each citing evidence numbers"],
 "contradictions_found": [], "missing_context": [], "evidence_gaps": [],
 "fact": "one sentence stating what the evidence shows, with its citation",
 "key_source": "name of the single most authoritative source used, or empty if none"}}"""


_MONTHS = {m: i for i, m in enumerate(
    ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"), 1
)}
_MONTH_YEAR = re.compile(r"\b(" + "|".join(_MONTHS) + r")\s+(19\d{2}|20\d{2})\b", re.IGNORECASE)


def news_window(claim_text: str, today: str) -> int | None:
    """Days of recent news to search, or None when the claim is about an event that ended
    before the window began (see gdelt_dates for how those are searched)."""
    start = date.fromisoformat(today) - timedelta(days=settings.NEWS_WINDOW_DAYS)
    years = [int(y) for y in _YEAR.findall(claim_text or "")]
    if years and min(years) < start.year:
        return None
    return settings.NEWS_WINDOW_DAYS


def gdelt_dates(claim_text: str, today: str) -> tuple[dict | None, str]:
    """GDELT date parameters and a label for the search log; params are None when the event
    predates GDELT's archive (GDELT_ARCHIVE_START), in which case GDELT is not queried.

    Recent claims search the last NEWS_WINDOW_DAYS. GDELT's default with no date at all is only
    the last ~3 months, so a claim about an older event searches the period it names instead:
    the named month (plus the following month, for follow-up coverage) or the whole named year,
    clamped to the archive start.
    """
    window = news_window(claim_text, today)
    if window:
        return {"timespan": f"{window}d"}, f"last {window}d"
    m = _MONTH_YEAR.search(claim_text or "")
    if m:
        month, year = _MONTHS[m.group(1).lower()], int(m.group(2))
        end_month, end_year = (month + 2, year) if month <= 10 else (month + 2 - 12, year + 1)
        start, end = date(year, month, 1), date(end_year, end_month, 1) - timedelta(days=1)
    else:
        year = min(int(y) for y in _YEAR.findall(claim_text))
        start, end = date(year, 1, 1), date(year, 12, 31)
    archive = date.fromisoformat(settings.GDELT_ARCHIVE_START)
    if end < archive:
        return None, f"skipped: event predates GDELT archive ({archive.year})"
    start = max(start, archive)
    params = {"startdatetime": start.strftime("%Y%m%d000000"), "enddatetime": end.strftime("%Y%m%d235959")}
    return params, f"{start.isoformat()} to {end.isoformat()}"


async def search_internal_kb(query: str, errors: list[str] | None = None) -> list[dict]:
    """Search the internal verified knowledge base (RAG v1)."""
    try:
        async with connection.session_factory()() as session:
            hits = await retrieve(
                query,
                session,
                threshold=settings.KB_SIMILARITY_THRESHOLD,
                k=settings.KB_TOP_K,
            )
    except Exception as exc:
        record_failure(errors, "Internal KB", failure_reason(exc))
        return []

    results = []
    for h in hits:
        name = f"{h.title} (Internal KB: {h.source_type})"
        url = h.source_url or f"internal://kb/{h.id}"
        results.append(
            {
                "origin": "internal",
                "name": name,
                "url": url,
                "title": h.title,
                "snippet": f"[Internal KB - {h.source_type}] {h.excerpt}",
                "published_at": None,
                "verified": h.verified,
                "kb_id": h.id,
                "kb_source_type": h.source_type,
            }
        )
    return results


def _logged(ctx: PipelineContext, provider: str, query: str, fn, *args):
    """Run one provider search and record provider, query, result count, status, time, top domains and error.

    status: ok (results), no_results (the search ran and found nothing), failed (error, timeout, refused) or
    skipped (paused after a recent failure). Only ok and no_results answers are cached."""

    async def run() -> list[dict]:
        errs: list[str] = []
        key = (id(fn), provider, repr(args))
        t0 = time.perf_counter()
        rows = _cache_get(key)
        cached = rows is not None
        if rows is None:
            rows = await fn(*args, errors=errs)
            if not errs:
                _cache_put(key, rows)
        if errs:
            status = "skipped" if all("paused" in e for e in errs) else "failed"
        else:
            status = "ok" if rows else "no_results"
        ctx.search_log.append(
            {
                "provider": provider,
                "query": query,
                "results": len(rows),
                "status": status,
                "ms": int((time.perf_counter() - t0) * 1000),
                "cached": cached,
                "domains": [tier_domain(r.get("tier_url") or r["url"]) for r in rows[:8]],
                "error": errs[0] if errs else None,
            }
        )
        ctx.provider_errors.extend(errs)
        return rows

    return run()


def publishers_first(items: list[dict]) -> list[dict]:
    """Keep the order, but put each publisher's first item before anyone's second: independent confirmation needs
    different publishers, and a list cut to its top entries should not be filled by one outlet."""
    from agents.evidence_rules import publisher

    seen: set[str] = set()
    first, rest = [], []
    for r in items:
        key = publisher(r)
        (rest if key in seen else first).append(r)
        seen.add(key)
    return first + rest


def search_status(search_log: list[dict]) -> str:
    """complete: every external search answered (results or none); partial: some failed or were skipped;
    failed: not one external search could run, so the claim was not actually checked."""
    rows = [r for r in search_log if r.get("provider") != "Internal KB" and r.get("status")]
    if not rows:
        return "complete"
    broken = [r for r in rows if r["status"] in ("failed", "skipped")]
    return "failed" if len(broken) == len(rows) else "partial" if broken else "complete"


def tier_domain(url: str) -> str:
    """'domain (tier N)' for the search log."""
    return f"{domain_of(url)} (t{tier_for(url)})"


async def _gather(ctx: PipelineContext) -> list[dict]:
    """Run all providers in parallel over expanded queries; dedupe by URL; tier by allow-list."""
    queries = expand_queries(ctx.search_queries or [], ctx.claim)
    base = queries[0] if queries else ctx.claim[:100]
    stripped = base.lower().replace("fact check", "").strip()
    news_q = queries[1] if len(queries) > 1 else stripped
    dates, date_label = gdelt_dates(f"{ctx.claim} {ctx.raw_text}", ctx.today)
    gq = gdelt_query(news_q) or gdelt_query(ctx.claim)
    fc_q = ctx.fact_check_query or stripped
    fc_keywords = keyword_query(ctx.claim)

    tasks = [
        _logged(ctx, "Internal KB", ctx.claim or stripped or base, search_internal_kb, ctx.claim or stripped or base),
    ]
    if dates is None:
        ctx.search_log.append({"provider": f"GDELT ({date_label})", "query": gq, "results": 0, "domains": [], "error": None})
    else:
        tasks.append(_logged(ctx, f"GDELT ({date_label})", gq, search_gdelt, gq, dates))
    tasks += [
        _logged(ctx, "Google Fact Check", fc_q, search_factchecks, fc_q),
        _logged(ctx, "NewsAPI", news_q, search_newsapi, news_q),
        _logged(ctx, "DuckDuckGo", base, search_duckduckgo, base),
        _logged(ctx, "Bing News", news_q, search_bing_news, news_q),
        _logged(ctx, "Google News", news_q, search_google_news, news_q),
        # Rumours are answered by "Fact check: ..." articles, which a search for the rumour's own words often misses.
        _logged(ctx, "Google News", f"{fc_q} fact check", search_google_news, f"{fc_q} fact check"),
    ]
    if base.lower() != news_q.lower():
        tasks.append(_logged(ctx, "Bing News", base, search_bing_news, base))
    fc_seen = {fc_q.lower()}
    for q in (stripped, fc_keywords):
        if q and q.lower() not in fc_seen:
            fc_seen.add(q.lower())
            tasks.append(_logged(ctx, "Google Fact Check", q, search_factchecks, q))
    tasks += [_logged(ctx, "NewsAPI", v, search_newsapi, v) for v in variant_queries(news_q, limit=1)]
    tasks += [_logged(ctx, "DuckDuckGo", q, search_duckduckgo, q) for q in queries[1:3]]
    batches = await asyncio.gather(*tasks)
    errors = ctx.provider_errors

    seen: set = set()
    items: list[dict] = []
    for batch in batches:
        for r in batch:
            key = r["url"].split("?")[0].split("#")[0].rstrip("/").lower()
            # The same article often comes back from several news searches under different links.
            title_key = (domain_of(r.get("tier_url") or r["url"]), re.sub(r"\W+", " ", (r.get("title") or "").lower()).strip()[:80])
            if key in seen or (title_key[1] and title_key in seen):
                continue
            seen.add(key)
            if title_key[1]:
                seen.add(title_key)
            r["tier"] = tier_for(r.get("tier_url") or r["url"])
            if r.get("origin") == "internal" and r.get("verified") and r["tier"] > 2:
                r["tier"] = 2
            r["credibility"] = TIER_SCORE[r["tier"]]
            items.append(r)
    # Deduplicate provider failure messages (several queries hit the same provider).
    ctx.provider_errors[:] = list(dict.fromkeys(errors))
    ctx.scanned_count = len(items)
    origin_rank = {"internal": 0, "factcheck": 1, "bingnews": 2, "gdelt": 2, "googlenews": 3, "newsapi": 3, "duckduckgo": 4}
    items.sort(key=lambda r: (r["tier"], origin_rank.get(r["origin"], 4)))
    picked, factchecks = [], 0
    for r in items:
        if r["origin"] == "factcheck":
            if factchecks >= MAX_FACTCHECK_CANDIDATES:
                continue
            factchecks += 1
        picked.append(r)
    picked = publishers_first(picked)
    ctx.search_status = search_status(ctx.search_log)
    logger.info(f"[{ctx.request_id}] evidence search {ctx.search_status}: " + "; ".join(
        f"{r['provider']}={r.get('status')}/{r['results']}/{r.get('ms')}ms" + (" cached" if r.get("cached") else "")
        for r in ctx.search_log))
    return picked[:MAX_CANDIDATES]


async def run(ctx: PipelineContext) -> AgentOutput:
    """Gather evidence, have the model assess it, and set the preliminary verdict.

    Evidence is only kept once the model has assessed it; if assessment fails, ctx.evidence is
    left empty so unassessed search hits can never count towards the uncertainty gate.
    """
    candidates = await _gather(ctx)
    ctx.evidence = candidates
    if not candidates:
        ctx.evidence = []
        return _no_evidence(ctx, scanned=0)
    try:
        return await _assess(ctx, candidates)
    except Exception:
        ctx.evidence = []
        raise


def _no_evidence(ctx: PipelineContext, scanned: int) -> AgentOutput:
    """Zero relevant sources: the verdict is UNVERIFIED and the model may not lean either way."""
    ctx.verdict = "UNVERIFIED"
    ctx.confidence = 0.0
    ctx.summary = ""
    ctx.reasoning_chain = []
    ctx.contradictions = []
    ctx.fact = ""
    ctx.key_source = ""
    failed = f" · {len(ctx.provider_errors)} provider failure(s)" if ctx.provider_errors else ""
    return AgentOutput(preview=f"{scanned} sources scanned · 0 relevant{failed} → UNVERIFIED (no evidence)")


async def _assess(ctx: PipelineContext, candidates: list[dict]) -> AgentOutput:
    """Model call + parsing for run()."""
    res = await call_judge(
        SYSTEM,
        PROMPT.format(
            today=ctx.today,
            claim=ctx.claim,
            claim_type=ctx.claim_type,
            satire=ctx.satire_signals,
            evidence=ctx.evidence_block(),
            verdicts=", ".join(VERDICTS),
        ),
        max_tokens=1200,
        temperature=0.0,  # the same evidence must get the same judgement
    )
    d = res.data

    by_index: dict[int, dict] = {}
    for a in d.get("assessments") or []:
        try:
            by_index[int(a.get("i", a.get("index", a.get("id"))))] = a
        except (TypeError, ValueError, AttributeError):
            continue
    if not by_index:
        # A missing assessment list is a malformed answer, not evidence of absence.
        raise LLMJSONError("Source tracer returned no usable relevance assessments")

    kept = []
    for i, ev in enumerate(candidates, 1):
        a = by_index.get(i, {})
        relevance = clamp(a.get("relevance"), default=0.0)
        if relevance < 0.35:
            continue
        stance = str(a.get("stance") or "NEUTRAL").upper()
        ev["stance"] = stance if stance in ("SUPPORTS", "REFUTES", "NEUTRAL") else "NEUTRAL"
        ev["relevance"] = relevance
        ev["candidate"] = i
        ev["credibility"] = round(TIER_SCORE[ev["tier"]] * (0.6 + 0.4 * relevance), 2)
        kept.append(ev)
    kept.sort(key=lambda e: (-e["credibility"], e["tier"]))
    ctx.evidence = publishers_first(kept)[:8]
    mapping = assign_refs(ctx.evidence)

    if not ctx.evidence:
        return _no_evidence(ctx, scanned=ctx.scanned_count)

    ctx.verdict = norm_verdict(d.get("verdict"))
    ctx.confidence = clamp(d.get("confidence"), default=0.5)
    ctx.summary = remap_candidate_citations(str(d.get("summary") or ""), mapping)
    ctx.reasoning_chain = [remap_candidate_citations(s, mapping) for s in str_list(d.get("reasoning"), 6)]
    ctx.fact = remap_candidate_citations(str(d.get("fact") or ""), mapping)
    ctx.key_source = str(d.get("key_source") or ctx.evidence[0]["name"]).strip()
    ctx.contradictions = [remap_candidate_citations(s, mapping) for s in str_list(d.get("contradictions_found"), 6)]
    ctx.missing_context = str_list(d.get("missing_context"), 6)
    ctx.model_gaps = str_list(d.get("evidence_gaps"), 6)

    refutes = sum(1 for e in ctx.evidence if e["stance"] == "REFUTES")
    supports = sum(1 for e in ctx.evidence if e["stance"] == "SUPPORTS")
    internal_count = sum(1 for e in ctx.evidence if e.get("origin") == "internal")
    external_count = len(ctx.evidence) - internal_count
    label = f"{len(ctx.evidence)} relevant ({internal_count} internal, {external_count} web)" if internal_count else f"{len(ctx.evidence)} relevant"
    preview = (
        f"{ctx.scanned_count} sources scanned · {label} · "
        f"{refutes} refute · {supports} support → {ctx.verdict} ({ctx.confidence:.0%})"
    )
    return AgentOutput(preview=preview, model=res.model, ms=res.ms)
