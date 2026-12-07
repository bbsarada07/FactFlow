"""decide_verdict: the honest-uncertainty gate, and the evidence rule it applies (agents/evidence_rules.py)."""
from agents import evidence_rules
from agents.orchestrator import decide_verdict


def src(name, url, stance="REFUTES", tier=2, relevance=0.9, title=None, origin="newsapi"):
    return {"name": name, "url": url, "tier": tier, "stance": stance, "relevance": relevance, "origin": origin,
            "title": title or f"{name} on the claim"}


ALT = src("Alt News", "https://www.altnews.in/a", tier=2, origin="factcheck", title="No, there is no kidnapping gang")
HINDU = src("The Hindu", "https://www.thehindu.com/b", title="Police deny child-lifting gang rumours in villages")
BLOG = src("someblog.in", "https://someblog.in/c", tier=3)


def model(verdict="FALSE", confidence=0.9, contradictions=("Police found no gang",), missing=()):
    """Model output in the shape the source tracer / deep reasoning agents produce."""
    return {"verdict": verdict, "confidence": confidence, "contradictions_found": list(contradictions),
            "missing_context": list(missing)}


def test_zero_sources_is_unverified():
    out = decide_verdict([], model())
    assert out["verdict"] == "UNVERIFIED" and out["confidence"] is None
    assert any("Only 0 independent high-credibility" in r for r in out["reasons"])


def test_two_independent_agreeing_sources_keep_the_model_verdict():
    out = decide_verdict([ALT, HINDU], model("FALSE", 0.9))
    assert out == {"verdict": "FALSE", "confidence": 0.9, "reasons": []}


def test_low_confidence_is_unverified():
    assert decide_verdict([ALT, HINDU], model("FALSE", 0.5))["verdict"] == "UNVERIFIED"


def test_no_contradictions_but_missing_context_is_unverified():
    out = decide_verdict([dict(ALT, stance="SUPPORTS"), dict(HINDU, stance="SUPPORTS")],
                         model("TRUE", 0.95, contradictions=(), missing=("No official statement",)))
    assert out["verdict"] == "UNVERIFIED" and any("missing" in r for r in out["reasons"])


def test_tier3_sources_do_not_count():
    assert decide_verdict([ALT, BLOG, dict(BLOG, url="https://other.in/d")], model("FALSE", 0.95))["verdict"] == "UNVERIFIED"


def test_model_unverified_is_never_upgraded():
    assert decide_verdict([ALT, HINDU], model("UNVERIFIED", 0.95, contradictions=()))["verdict"] == "UNVERIFIED"


def test_true_needs_supporting_sources():
    supporting = [dict(ALT, stance="SUPPORTS"), dict(HINDU, stance="SUPPORTS")]
    assert decide_verdict(supporting, model("TRUE", 0.9, contradictions=()))["verdict"] == "TRUE"
    # The same two sources refuting the claim cannot carry a TRUE verdict.
    assert decide_verdict([ALT, HINDU], model("TRUE", 0.9, contradictions=()))["verdict"] == "UNVERIFIED"


def test_missing_confidence_is_unverified():
    assert decide_verdict([ALT, HINDU], model("FALSE", None))["verdict"] == "UNVERIFIED"


# ----------------------------------------------------------------------------------------- evidence rule


def test_neutral_or_irrelevant_sources_never_count():
    neutral = [dict(ALT, stance="NEUTRAL"), dict(HINDU, stance="NEUTRAL")]
    assert decide_verdict(neutral, model("FALSE", 0.95))["verdict"] == "UNVERIFIED"
    weak = [dict(ALT, relevance=0.4), dict(HINDU, relevance=0.4)]
    assert decide_verdict(weak, model("FALSE", 0.95))["verdict"] == "UNVERIFIED"


def test_one_publisher_twice_is_one_source():
    same = [ALT, src("Alt News", "https://www.altnews.in/hindi/x", title="A different article about it")]
    assert evidence_rules.check(same, "FALSE").independent == 1
    assert decide_verdict(same, model("FALSE", 0.95))["verdict"] == "UNVERIFIED"
    subdomains = [src("Fact Crescendo", "https://english.factcrescendo.com/a", title="One"),
                  src("Fact Crescendo", "https://www.factcrescendo.com/b", title="Two")]
    assert evidence_rules.check(subdomains, "FALSE").independent == 1


def test_outlets_repeating_one_announcement_are_one_source():
    headline = "RBI says all 14 designs of the Rs 10 coin are valid legal tender"
    copies = [src("NDTV", "https://www.ndtv.com/a", title=headline),
              src("Hindustan Times", "https://www.hindustantimes.com/b", title=headline + " (PTI)")]
    assert evidence_rules.check(copies, "FALSE").independent == 1
    assert decide_verdict(copies, model("FALSE", 0.95))["verdict"] == "UNVERIFIED"


def test_independent_reports_of_the_same_event_count_separately():
    reports = [src("The Hindu", "https://www.thehindu.com/a", stance="SUPPORTS",
                   title="Schools and colleges in Hyderabad closed for Ganesh immersion"),
               src("Telegraph", "https://www.telegraphindia.com/b", stance="SUPPORTS",
                   title="Telangana declares holiday for schools on Ganesh Nimajjanam day")]
    assert evidence_rules.check(reports, "TRUE").independent == 2


def test_one_official_primary_source_that_settles_the_claim_is_enough():
    rbi = src("RBI", "https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=1", tier=1, relevance=0.95,
              title="RBI: all Rs 10 coins are legal tender")
    assert evidence_rules.check([rbi], "FALSE").primary
    assert decide_verdict([rbi], model("FALSE", 0.9))["verdict"] == "FALSE"
    # ...but only when it directly establishes the claim.
    assert decide_verdict([dict(rbi, relevance=0.65)], model("FALSE", 0.9))["verdict"] == "UNVERIFIED"
    # A wire service is tier 1 but reports what others said: it is not a primary source.
    wire = src("ANI", "https://www.aninews.in/x", tier=1, relevance=0.95)
    assert not evidence_rules.check([wire], "FALSE").primary


def test_credible_sources_that_disagree_give_no_verdict():
    out = decide_verdict([ALT, HINDU, src("NDTV", "https://www.ndtv.com/z", stance="SUPPORTS", title="Gang arrested"),
                          src("Mint", "https://www.livemint.com/y", stance="SUPPORTS", title="Police confirm gang")],
                         model("FALSE", 0.9))
    assert out["verdict"] == "UNVERIFIED" and any("disagree" in r for r in out["reasons"])


def test_fact_checks_are_not_required():
    news_only = [src("NDTV", "https://www.ndtv.com/a", stance="SUPPORTS", title="Chandrayaan-3 lands near south pole"),
                 src("The Hindu", "https://www.thehindu.com/b", stance="SUPPORTS", title="Vikram lander touches down")]
    assert decide_verdict(news_only, model("TRUE", 0.95, contradictions=()))["verdict"] == "TRUE"
    from agents.uncertainty import evidence_gaps

    assert "No published fact-check found" not in evidence_gaps(news_only, [], "text", verdict="TRUE")
    assert "No published fact-check found" in evidence_gaps([], [], "text", verdict="UNVERIFIED")


def test_search_status_tells_failed_searches_from_empty_ones():
    from agents.source_tracer import search_status

    ran_empty = [{"provider": "Bing News", "status": "no_results"}, {"provider": "Google News", "status": "no_results"}]
    some_down = [{"provider": "Bing News", "status": "ok"}, {"provider": "DuckDuckGo", "status": "failed"}]
    all_down = [{"provider": "Bing News", "status": "failed"}, {"provider": "DuckDuckGo", "status": "skipped"},
                {"provider": "Internal KB", "status": "ok"}]
    assert search_status(ran_empty) == "complete"
    assert search_status(some_down) == "partial"
    assert search_status(all_down) == "failed"
