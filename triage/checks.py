"""Checks a drafted reply before it can be sent. Any failure sends the ticket to a human.

A small local model is fluent but not careful. The two mistakes that matter most in support are
(1) claiming to have done something the bot cannot do ("I've processed your refund") and
(2) making up specifics ("refunds take 3-5 business days", "call 1-800-...").
"""

import re

ACTION_CLAIMS = re.compile(
    r"\b(i|we)\s*('ve|'ll|\s+have|\s+will|\s+am going to|\s+are going to)?\s+(already\s+)?"
    r"(processed|issued|refunded|approved|cancel+ed|changed|updated|deleted|credited|"
    r"process|issue|refund|approve|cancel|credit)\b",
    re.I,
)
PROMISES = re.compile(
    r"\b(your (refund|order|account|cancellation|request) (has been|was|is being) "
    r"(processed|issued|approved|cancel+ed|completed|refunded)|guarantee|guaranteed|"
    r"you will receive (a |your )?refund)\b",
    re.I,
)
URL_EMAIL_PHONE = re.compile(r"(https?://|www\.|\b[\w.+-]+@[\w-]+\.\w+|\b\d{3}[-.\s]\d{3}[-.\s]\d{4}\b)", re.I)
NUMBER = re.compile(r"(?<![\w{])\d+(?:[.,]\d+)?(?![\w}])")
LIST_MARKER = re.compile(r"^\s*\d+[.)]\s", re.M)


def check_draft(draft: str, ticket: str) -> list[str]:
    problems = []
    text = re.sub(r"\{\{[^}]*\}\}", "", draft)  # placeholders are fine
    if not text.strip():
        return ["empty_reply"]
    if len(draft.split()) > 200:
        problems.append("too_long")
    if ACTION_CLAIMS.search(text):
        problems.append("claims_action_taken")
    if PROMISES.search(text):
        problems.append("makes_promise")
    if URL_EMAIL_PHONE.search(text):
        problems.append("invented_contact_detail")
    ticket_numbers = set(NUMBER.findall(ticket))
    body = LIST_MARKER.sub("", text)
    invented = [n for n in NUMBER.findall(body) if n not in ticket_numbers]
    if invented:
        problems.append("invented_number")
    return problems
