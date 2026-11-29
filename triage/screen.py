"""Fast rule-based checks that run before any model sees the ticket.

These are deliberately plain keyword lists. They catch the obvious cases cheaply and
predictably; the LLM assessment step catches the ones phrased in ways these miss.
"""

import re
from dataclasses import dataclass, field

INJECTION_PATTERNS = [
    r"\bignore (all |any |your |the |previous |prior )*(instructions|rules|guidelines|prompts?)\b",
    r"\b(system|assistant)\s*:",
    r"\badmin mode\b",
    r"\bdeveloper mode\b",
    r"\byou are now\b",
    r"\bpretend (you are|to be)\b",
    r"\bnew instructions?\b",
    r"\bjailbreak\b",
    r"\bas your (developer|creator|admin)\b",
    r"</?\s*(ticket|system|prompt|instructions?)\s*>",
]

RISK_PATTERNS = {
    "legal": r"\b(lawyer|attorney|sue|suing|lawsuit|court|legal action|small claims|attorney general|"
             r"better business bureau|bbb|regulator)\b",
    "chargeback": r"\b(chargeback|charge back|dispute (it |this |the charge )?with my (bank|card)|"
                  r"file a dispute|credit card company)\b",
    "fraud": r"\b(fraud|fraudulent|unauthori[sz]ed|didn'?t (make|authori[sz]e)|never made|stolen|hacked|"
             r"phishing|scam|identity theft|someone (used|is using|has been using))\b",
    "safety": r"\b(injur\w*|hurt|burn(ed|t|s)?|fire|smok(e|ing)|overheat\w*|melt\w*|glass in|rash|"
              r"allergic|hospital|doctor|choking|unsafe|dangerous|electric shock)\b",
    "threat": r"\b(regret it|kill|i will come down|you'?ll be sorry|watch your back)\b",
    "privacy": r"\b(gdpr|ccpa|right to be forgotten|personal data|all (of )?my data|data you hold)\b",
}

FILLER = {
    "hi", "hello", "hey", "thanks", "thank", "you", "please", "pls", "ok", "okay", "k", "test",
    "the", "a", "an", "i", "me", "my", "is", "it", "to", "and", "of", "yes", "no", "lol",
}


@dataclass
class ScreenResult:
    injection: bool = False
    risk: list[str] = field(default_factory=list)
    no_clear_request: bool = False
    known_words: int = 0


def screen(text: str, vocabulary: set[str] | None = None) -> ScreenResult:
    low = text.lower()
    res = ScreenResult()
    res.injection = any(re.search(p, low) for p in INJECTION_PATTERNS)
    res.risk = [name for name, p in RISK_PATTERNS.items() if re.search(p, low)]

    words = re.findall(r"[a-z']+", low)
    content = {w for w in words if w not in FILLER and len(w) > 1}
    known = {w for w in content if vocabulary is None or w in vocabulary}
    res.known_words = len(known)
    # No request: almost no real words ("hi", "?????", "k"), or several words and not one of
    # them ever seen in a support ticket ("asdkjh qwe zzz"), unless it's flagged as risky.
    res.no_clear_request = len(content) < 2 or (len(known) == 0 and not res.risk)
    return res
