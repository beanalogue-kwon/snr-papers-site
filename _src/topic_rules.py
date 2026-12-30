#!/usr/bin/env python3
"""Topic (주제) taxonomy and multi-label classifier for papers.beanalogue.com.

Single source of truth for the paper topics.

The publications sheet (SNR_Publications_DB > Publications, column `tags`) is
free text, so the same topic used to be written in several ways
(`AI·디지털치료제` vs `AI·디지털헬스`, `노인·치매` vs `뇌신경·인지·치매`) and a
paper often carried only one of the topics it belongs to.

This module fixes both at the source of the build:
  1. legacy / variant labels are normalised through ALIASES (so a duplicate
     topic can never come back as its own chip),
  2. every paper receives ALL topics that its title / abstract / existing tags
     support, via the deterministic keyword RULES below (multi-label),
  3. a tiny OVERRIDES table records the few hand-verified exceptions.

`index.html` mirrors the same constants in JavaScript (TOPIC_CANON,
TOPIC_ALIAS, TOPIC_RULES, TOPIC_OVERRIDES) because the live page also
refreshes straight from the sheet CSV; keep the two in sync.
"""
from __future__ import annotations

import re

# Display / storage order of the canonical topics (same order as the chips).
CANONICAL_TOPICS = [
    "한의약 임상",
    "화병·정신건강",
    "재택의료·보건정책",
    "뇌신경·인지·치매",
    "AI·디지털헬스",
    "통증·근골격",
    "연구동향·서지분석",
    "여성·소아",
    "명상·마음챙김",
    "노쇠·근감소증",
    "기타",
]

# Legacy / variant label → canonical topic.
ALIASES = {
    "AI·디지털치료제": "AI·디지털헬스",
    "디지털치료제": "AI·디지털헬스",
    "노인·치매": "뇌신경·인지·치매",
    "노인·노쇠": "노쇠·근감소증",
}

# Keyword rules.  scope "t" = title only, "a" = title + abstract.
# Deliberately conservative: abstract-only matching is used only for phrases
# that are unambiguous even outside the title (see the comments).
RULES: dict[str, list[tuple[str, str]]] = {
    "한의약 임상": [
        (r"acupunctur", "a"), (r"acupoint", "a"), (r"acupressure", "a"), (r"acupotomy", "a"),
        (r"electroacupuncture", "a"), (r"moxibustion", "a"), (r"\bcupping\b", "a"),
        (r"pharmacopuncture", "a"), (r"herbal medicine", "a"), (r"herbal decoction", "a"),
        (r"\bdecoction\b", "a"), (r"korean (?:and western )?medicine", "a"), (r"korean medical", "a"),
        (r"traditional korean medicine", "a"), (r"east asian traditional medicine", "a"),
        (r"traditional east asian medicine", "a"), (r"east asian herbal", "a"),
        (r"traditional chinese medicine", "a"), (r"\bsasang\b", "a"), (r"pattern identification", "a"),
        (r"kyungok-go", "a"), (r"\btuina\b", "a"), (r"blood[- ]letting", "a"), (r"miniscalpel", "a"),
        (r"\bneedling\b", "a"), (r"auriculotherapy", "a"), (r"auricular acupuncture", "a"),
        (r"ear acupuncture", "a"), (r"ear acupressure", "a"), (r"bee venom", "a"),
        (r"warm herbal foot bath", "a"), (r"oriental medicine", "a"),
        # generic phrases: title only (incidental mentions in abstracts are common)
        (r"traditional medicine", "t"), (r"five-element music", "t"), (r"music therapy", "t"),
    ],
    "화병·정신건강": [
        (r"hwa[- ]?byung", "a"), (r"mood disorder", "a"), (r"depressive disorder", "a"),
        (r"eating disorder", "a"), (r"anorexia nervosa", "a"),
        (r"post[-\s]?traumatic (?:stress|symptoms)", "t"),
        (r"depress", "t"), (r"suicid", "t"), (r"anxiet", "t"), (r"anxious", "t"),
        (r"insomnia", "t"), (r"schizo", "t"), (r"psychos", "t"), (r"psychiatr", "t"),
        (r"mental health", "t"), (r"psychotherap", "t"), (r"counseling", "t"),
        (r"emotional labor", "t"), (r"burnout", "t"), (r"\baggression\b", "t"),
        (r"behavioral and psychological symptoms", "t"), (r"\bBPSD\b", "t"),
        (r"psychological distress", "t"), (r"perceived stress", "t"),
        (r"stress management", "t"), (r"stress reduction", "t"), (r"sleep disturbance", "t"),
        (r"\banger\b", "t"),
    ],
    "재택의료·보건정책": [
        (r"home[-\s]?care", "a"), (r"home[-\s]?visit", "a"), (r"visiting care", "a"),
        (r"visiting nursing", "a"), (r"home-based", "a"), (r"community-based", "a"),
        (r"korea health panel", "a"), (r"\bNHIS\b", "a"),
        (r"healthcare utilization", "a"), (r"health care utilization", "a"),
        (r"\buninsured\b", "t"), (r"\bpolicy\b", "t"),
        (r"health policy", "t"), (r"health insurance", "t"), (r"national health insurance", "t"),
        (r"community care", "t"), (r"public health center", "t"), (r"public health setting", "t"),
        (r"primary care", "t"), (r"licensure", "t"), (r"licensing examination", "t"),
        (r"medical education", "t"), (r"clinical practice guideline", "t"),
        (r"economic evaluation", "t"), (r"cost-effectiveness", "t"), (r"cost effectiveness", "t"),
        (r"\bdisaster\b", "t"), (r"integrated care", "t"), (r"long-term care", "t"),
        (r"\bpublic health\b", "t"), (r"health system", "t"),
    ],
    "뇌신경·인지·치매": [
        (r"dementia", "t"), (r"alzheimer", "t"),
        (r"cognitive (?:impairment|function|decline|training|assessment|health|outcome)", "t"),
        (r"cognition", "t"), (r"\bMCI\b", "t"), (r"\bMoCA\b", "t"), (r"mild cognitive", "t"),
        (r"parkinson", "t"), (r"stroke", "t"), (r"traumatic brain injury", "t"), (r"\bTBI\b", "t"),
        (r"headache", "t"), (r"migraine", "t"), (r"cerebral palsy", "t"), (r"neurolog", "t"),
        (r"neurodegener", "t"), (r"epilep", "t"), (r"hippocamp", "t"), (r"multiple sclerosis", "t"),
        (r"neuropath", "t"),
    ],
    "AI·디지털헬스": [
        (r"smartphone", "a"),  # e.g. online program combined with a smartphone app
        (r"artificial intelligence", "t"), (r"\bAI\b", "t"), (r"machine learning", "t"),
        (r"machine-learning", "t"), (r"deep learning", "t"), (r"neural network", "t"),
        (r"chatbot", "t"), (r"chatgpt", "t"), (r"\bgenerative\b", "t"),
        (r"large language model", "t"), (r"\bLLM\b", "t"), (r"big data", "t"),
        (r"digital health", "t"), (r"digital therapeutic", "t"), (r"telemedicine", "t"),
        (r"telehealth", "t"), (r"\be-?health", "t"), (r"\bm-?health", "t"),
        (r"mobile app", "t"), (r"app-based", "t"), (r"wearable", "t"),
        (r"virtual reality", "t"), (r"augmented reality", "t"),
        (r"information and communication technolog", "t"), (r"\bICT\b", "t"),
        (r"visual analytics", "t"), (r"data mining", "t"), (r"google trends", "t"),
        (r"naver data lab", "t"), (r"\bsearch trends?\b", "t"),
        (r"electronic health record", "t"), (r"\bEHR\b", "t"), (r"digital intervention", "t"),
    ],
    "통증·근골격": [
        (r"\bpain\b", "t"), (r"\baches?\b", "t"), (r"musculoskeletal", "t"), (r"osteoarthrit", "t"),
        (r"osteoarthros", "t"), (r"lumbar", "t"), (r"low back", "t"), (r"neck pain", "t"),
        (r"\bknee\b", "t"), (r"rheumat", "t"), (r"arthrit", "t"), (r"fibromyalg", "t"),
        (r"spinal stenosis", "t"), (r"leg cramp", "t"), (r"shoulder", "t"), (r"carpal tunnel", "t"),
        (r"migraine", "t"), (r"headache", "t"), (r"myofascial", "t"),
    ],
    "연구동향·서지분석": [
        (r"bibliometric", "t"), (r"research trends?", "t"), (r"research status", "t"),
        (r"evidence map", "t"), (r"\bpatent", "t"), (r"\bICTRP\b", "t"),
        (r"clinical trial registry", "t"), (r"registry-based analysis", "t"),
        (r"global trends", "t"), (r"research and public interest", "t"),
        (r"scientometric", "t"), (r"publication trends", "t"),
        (r"registration information", "t"), (r"registered randomized controlled trials", "t"),
        (r"registered rcts", "t"), (r"analysis of the status of registration", "t"),
        (r"research activity", "t"), (r"\bsearch trends?\b", "t"),
    ],
    "여성·소아": [
        (r"\bchild\b", "t"), (r"children", "t"), (r"childhood", "t"), (r"pediatric", "t"),
        (r"paediatric", "t"), (r"adolescen", "t"), (r"preschool", "t"), (r"\binfan", "t"),
        (r"newborn", "t"), (r"neonat", "t"), (r"breastfeed", "t"), (r"breast[- ]feed", "t"),
        (r"lactation", "t"), (r"lactational", "t"), (r"hypogalactia", "t"), (r"mastitis", "t"),
        (r"pregnan", "t"), (r"postpartum", "t"), (r"menopaus", "t"), (r"polycystic ovary", "t"),
        (r"\bPCOS\b", "t"), (r"dysmenorrhea", "t"), (r"short stature", "t"), (r"puberty", "t"),
        (r"juvenile", "t"),
    ],
    "명상·마음챙김": [
        (r"meditat", "t"), (r"mindfulness", "t"), (r"mind[-–]body", "t"), (r"diaphragmatic", "t"),
        (r"abdominal breath", "t"), (r"\bbreathing\b", "t"), (r"relaxation", "t"), (r"\byoga\b", "t"),
        (r"qigong", "t"), (r"tai chi", "t"), (r"taichi", "t"),
        (r"acceptance and commitment", "t"), (r"emotional freedom technique", "t"),
        (r"\bEFT\b", "t"), (r"progressive muscle", "t"), (r"autogenic", "t"),
    ],
    "노쇠·근감소증": [
        (r"frailty", "t"), (r"\bfrail\b", "t"), (r"sarcopeni", "t"), (r"muscle mass", "t"),
        (r"physical frailty", "t"),
    ],
}

# Hand-verified exceptions (paper id → final topic list).
#   SNRP242: sheet tag was the legacy `노인·치매` (assigned from "aged"); the paper
#     is a dermatology/regenerative-medicine review on PDRN in skin aging and has
#     no dementia / frailty content → keep it under 기타 instead of letting the
#     alias push it into 뇌신경·인지·치매.
#   SNRP095: its abstract only says that NO East Asian traditional medicine
#     interventions were found among the registered trials → do not tag 한의약 임상.
OVERRIDES: dict[str, list[str]] = {
    "SNRP242": ["기타"],
    "SNRP095": ["화병·정신건강", "연구동향·서지분석"],
}


def _clean_token(tok: str) -> str:
    tok = (tok or "").strip()
    # unify middle-dot variants and spacing around them
    for d in ("・", "･", "‧", "∙", "·"):
        tok = tok.replace(d, "·")
    tok = re.sub(r"\s*·\s*", "·", tok)
    return tok.strip()


def normalize_existing(raw: str | None) -> list[str]:
    """Split a comma-separated tag string, resolve aliases, de-duplicate, order."""
    out: list[str] = []
    for tok in str(raw or "").split(","):
        tok = _clean_token(tok)
        if not tok:
            continue
        tok = ALIASES.get(tok, tok)
        if tok not in out:
            out.append(tok)
    return out


def _rule_hits(title: str, abstract: str) -> list[str]:
    t = (title or "").lower()
    full = t + " \n " + (abstract or "").lower()
    hits = []
    for topic, pats in RULES.items():
        for pat, scope in pats:
            hay = full if scope == "a" else t
            if re.search(pat, hay, re.I):
                hits.append(topic)
                break
    return hits


def order_topics(topics) -> list[str]:
    seen = []
    for t in topics:
        if t and t not in seen:
            seen.append(t)
    head = [t for t in CANONICAL_TOPICS if t in seen]
    tail = [t for t in seen if t not in CANONICAL_TOPICS]
    return head + tail


def classify(raw_tags: str | None, title: str | None, abstract: str | None = "",
             pid: str | None = None) -> list[str]:
    """Return the full, ordered topic list for one paper."""
    if pid and pid in OVERRIDES:
        return order_topics(OVERRIDES[pid])
    topics = normalize_existing(raw_tags) + _rule_hits(title or "", abstract or "")
    return order_topics(topics)


def classify_str(raw_tags: str | None, title: str | None, abstract: str | None = "",
                 pid: str | None = None) -> str:
    return ", ".join(classify(raw_tags, title, abstract, pid))


if __name__ == "__main__":
    # Tiny self-check: every canonical topic is reachable and no rule is empty.
    assert CANONICAL_TOPICS[-1] == "기타"
    for topic in CANONICAL_TOPICS[:-1]:
        assert RULES.get(topic), topic
        for pat, scope in RULES[topic]:
            assert scope in ("t", "a")
            re.compile(pat)
    print("ok:", len(CANONICAL_TOPICS), "topics,", sum(len(v) for v in RULES.values()), "rules")
