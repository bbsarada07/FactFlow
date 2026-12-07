"""The evidence rule every verdict must pass, in one place (the gate, the evidence gaps and the result page use it).

A definite verdict (TRUE, FALSE, MISLEADING, SATIRE) needs evidence that points the same way, from sources that are
credible and independent of each other:

- Only sources that are relevant (relevance >= MIN_RELEVANCE) and whose stance agrees with the verdict count:
  SUPPORTS for TRUE, REFUTES for FALSE, either for MISLEADING and SATIRE. Neutral background never counts.
- Only credibility tiers 1-2 count (the fixed allow-lists in config.py, never the model's opinion).
- Copies are counted once: two articles from the same publisher, or several outlets carrying the same wire story or
  press release (near-identical headlines), are one source.
- Enough means MIN_STRONG_SOURCES independent sources, or one official primary source (PRIMARY_DOMAINS: the body
  that issued the rule, statement or data) that directly establishes the claim (relevance >= PRIMARY_RELEVANCE).
- If independent credible sources point the other way as strongly, the evidence is in conflict: no definite verdict.

Fact-checks are evidence like any other source: never required, and a fact-check about a different rumour is
neutral, so it cannot block or carry a verdict on its own.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from rapidfuzz import fuzz

from config import settings
from services.tiers import domain_of

STRONG_TIERS = (1, 2)
MIN_RELEVANCE = 0.6
PRIMARY_RELEVANCE = 0.8
# Two headlines this close (rapidfuzz ratio, character by character) are one wire story or press release carried by
# several outlets. Independent reports of the same event are worded differently and stay separate sources.
SAME_STORY = 90
_SECOND_LEVEL = {"co", "gov", "nic", "org", "ac", "net", "res", "edu", "com"}

AGREES = {"TRUE": ("SUPPORTS",), "FALSE": ("REFUTES",), "MISLEADING": ("SUPPORTS", "REFUTES"),
          "SATIRE": ("SUPPORTS", "REFUTES")}
OPPOSES = {"TRUE": ("REFUTES",), "FALSE": ("SUPPORTS",)}


def _host(e: dict) -> str:
    return domain_of(e.get("tier_url") or e.get("url") or "")


def publisher(e: dict) -> str:
    """The publishing organisation: english.factcrescendo.com and factcrescendo.com are one; so are the Times
    group's indiatimes.com sites. Falls back to the source name when there is no address."""
    host = _host(e)
    if not host:
        return (e.get("name") or "").strip().lower()
    parts = host.split(".")
    if len(parts) >= 3 and len(parts[-1]) == 2 and parts[-2] in _SECOND_LEVEL:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def is_primary(e: dict) -> bool:
    """An official body that issues the rules, statements or data claims are about (not a newsroom reporting them)."""
    host = _host(e)
    for d in (x.strip().lower() for x in settings.PRIMARY_DOMAINS.split(",") if x.strip()):
        if (d.startswith(".") and host.endswith(d)) or host == d or host.endswith("." + d):
            return True
    return False


def _relevance(e: dict) -> float:
    try:
        return float(e.get("relevance", 1.0))
    except (TypeError, ValueError):
        return 0.0


def _headline(e: dict) -> str:
    return re.sub(r"\W+", " ", (e.get("title") or "").lower()).strip()


def _core(headline: str) -> str:
    """A headline without the agency tag or outlet name outlets add to a copied story."""
    return re.sub(r"\b(pti|ani|ians|reuters|ap|afp)\b", " ", headline).strip()


def independent_count(items: list[dict]) -> int:
    """How many independent sources these are: one per publisher, and one per story that several outlets copied."""
    groups: list[tuple[set[str], list[str]]] = []
    for e in items:
        pub, head = publisher(e), _headline(e)
        for pubs, heads in groups:
            if pub in pubs or (head and any(h and fuzz.ratio(_core(head), _core(h)) >= SAME_STORY for h in heads)):
                pubs.add(pub)
                heads.append(head)
                break
        else:
            groups.append(({pub}, [head]))
    return len(groups)


def strong(evidence: list[dict], stances: tuple[str, ...] | None = None) -> list[dict]:
    """Relevant tier 1-2 sources, optionally only those with one of `stances`."""
    return [e for e in evidence if e.get("tier") in STRONG_TIERS and _relevance(e) >= MIN_RELEVANCE
            and (stances is None or (e.get("stance") or "NEUTRAL").upper() in stances)]


@dataclass(frozen=True)
class EvidenceCheck:
    verdict: str
    independent: int  # independent credible sources that agree with the verdict
    primary: bool  # an official primary source directly establishes the claim
    opposing: int  # independent credible sources that point the other way

    @property
    def enough(self) -> bool:
        return self.primary or self.independent >= settings.MIN_STRONG_SOURCES

    @property
    def conflict(self) -> bool:
        return self.opposing > 0 and self.opposing >= max(self.independent, 1 if self.primary else 0)

    @property
    def sufficient(self) -> bool:
        return self.enough and not self.conflict

    def reasons(self) -> list[str]:
        out = []
        if not self.enough:
            plural = "" if self.independent == 1 else "s"
            out.append(f"Only {self.independent} independent high-credibility (tier 1-2) source{plural} back this "
                       f"verdict; at least {settings.MIN_STRONG_SOURCES} are needed, or one official primary source "
                       "that settles the claim directly.")
        if self.conflict:
            out.append("High-credibility sources disagree about this claim, so no definite verdict is given.")
        return out


def check(evidence: list[dict], verdict: str) -> EvidenceCheck:
    """Apply the evidence rule to the model's verdict."""
    agrees = strong(evidence, AGREES.get(verdict, ()))
    opposes = strong(evidence, OPPOSES.get(verdict, ()))
    primary = any(is_primary(e) and _relevance(e) >= PRIMARY_RELEVANCE for e in agrees)
    return EvidenceCheck(verdict, independent_count(agrees), primary, independent_count(opposes))
