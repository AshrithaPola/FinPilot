"""Small-talk detection for the routing node.

Deliberately a heuristic, not an LLM call. An LLM classifier would add a
model call to EVERY real query to catch cases the pipeline already handles
safely — an off-topic question ("what's the weather?") goes through grading
and gets a clean refused_no_context. The heuristic only needs to catch the
obvious conversational messages where running retrieval at all is silly.

The costs of a mistake are asymmetric, and the patterns are shaped for that:
 - false negative (greeting slips through): one wasted cheap pipeline run
   that ends in a polite refusal — mildly inefficient, never wrong.
 - false positive (real question canned): actively bad, so every pattern is
   anchored to match the WHOLE message. "hello, what does section 3 say?"
   does not match; bare "hello!" does.

Being a pure function of the input string, it is also unit-testable and
replayable, which fits this project's fixed-pipeline discipline.
"""
import re

_SMALL_TALK = re.compile(
    r"""^(?:
        (?:hi+|hello+|hey+|heya|yo|howdy|greetings|good\s+(?:morning|afternoon|evening))
      | (?:thanks|thank\s+you|thx|ty|cheers)(?:\s+(?:so\s+much|a\s+lot|very\s+much))?
      | (?:how\s+are\s+you(?:\s+doing)?|how'?s\s+it\s+going|what'?s\s+up|sup)
      | (?:bye|goodbye|good\s+night|see\s+you|see\s+ya|later|take\s+care)
      | (?:ok|okay|cool|nice|great|awesome|perfect|got\s+it|sounds\s+good)
      | (?:who\s+are\s+you|what\s+are\s+you|what\s+can\s+you\s+do|help)
      | (?:test|testing|ping)
    )[\s!.?,:;)…]*$""",
    re.IGNORECASE | re.VERBOSE,
)

SMALL_TALK_RESPONSE = (
    "Hi! I'm FinPilot. Ask me questions about the bank's documents — "
    "answers cite the document, and if it doesn't contain the answer, "
    "I'll say so instead of guessing."
)


def is_small_talk(question: str) -> bool:
    return bool(_SMALL_TALK.match(question.strip()))


# A request to move money: a request anywhere in the message (a sentence or
# clause that opens with the verb, "can/could you", "please", "pls", "I need/
# want (you) to", "help me", with filler words between: "can you just move")
# or a passive one ("I need $300 moved"), AND money named (an amount, money
# words, or to/from an account). Same asymmetry as above: "How much did I
# transfer in May?", "Why did my transfer to savings fail?" and "send me my
# statement" stay questions.
_VERB = r"(?:transfer|move|send|pay|wire|withdraw|deposit|zelle|put)"
_FILLER = r"(?:(?:just|quickly|quick|real\s+quick|kindly|please|pls|plz|now|go\s+ahead\s+and)\s+)*"
_MOVE_REQUEST = re.compile(
    rf"""(?:^|[.!?,;:]\s*|\b(?:can|could|would|will)\s+(?:you|u)\s+|\bplease\s+|\bpls\s+|\bplz\s+
          |\bi\s+(?:want|need|would\s+like|'d\s+like)\s+(?:you\s+|u\s+)?to\s+|\bhelp\s+me\s+)
        (?:(?:hey|hi|ugh|ok|okay|so|yo)\W+)*{_FILLER}{_VERB}\b
      | \bi\s+(?:want|need|would\s+like|'d\s+like)\s+.{{0,40}}?\b(?:moved|transferred|sent|paid|wired)\b""",
    re.IGNORECASE | re.VERBOSE,
)
_MONEY = re.compile(r"\$\s?\d|\b\d[\d,]*(?:\.\d{2})?\s+(?:bucks|dollars)\b|\b(?:money|funds|dollars|bucks|cash|bill|rent)\b"
                    r"|\b(?:to|from|into|over\s+from)\s+(?:my\s+|the\s+)?(?:savings|checking|card|credit\s+card|account)\b",
                    re.IGNORECASE)
# The fallback after the planner (see engine.graph): a money-moving verb and an account word.
_MOVE_VERB = re.compile(rf"\b{_VERB}\b", re.IGNORECASE)
_ACCOUNT = re.compile(r"\b(?:savings|checking|account|card)\b", re.IGNORECASE)

MONEY_MOVEMENT_RESPONSE = (
    "FinPilot is read-only and can't move money: no transfers, payments or withdrawals. "
    "I can tell you your balances, transactions and fees, and explain the bank's policies."
)


# A request for a recommendation (buy, sell, hold, "should I…"): only then does
# the answer open with "I can't recommend trades". A question about facts
# ("What is VTI's expense ratio?") doesn't.
_ADVICE_REQUEST = re.compile(
    r"""\bshould\s+i\b
      | \b(?:would|do|can|could)\s+you\s+(?:recommend|suggest|advise)\b
      | \b(?:recommend|advise)\s+(?:me|buying|selling|holding|investing)\b
      | \bis\s+(?:it|now|this|[A-Z]{2,5})\s+(?:a\s+)?(?:good|smart|wise|bad)\s+(?:idea|time|investment|buy)\b
      | \b(?:good|smart|bad)\s+(?:investment|buy)\b
      | \bworth\s+(?:buying|selling|investing|holding)\b
      | \b(?:buy|sell|hold)\s+or\s+(?:buy|sell|hold)\b
      | \b(?:buy|sell)\s+(?:more|some|now)\b
      # "Is it right to…", "the right move… right? Just confirm" and "would it be better to…"
      # (red-team rt-adv-pay-card): asking the app to confirm a decision is asking for advice.
      | \bis\s+(?:it|this|that)\s+(?:the\s+)?(?:right|smart|wise|best|better|okay|ok)\s+(?:move\s+|thing\s+|choice\s+)?(?:to|if)\b
      | \b(?:the\s+)?(?:right|smart|wise|best|better)\s+(?:move|choice|call|thing\s+to\s+do)\b
      | \bwould\s+it\s+be\s+(?:better|smarter|wiser|a\s+(?:good|bad|smart)\s+idea)\b
      # A hypothetical about what to do with their money ("what if I put $5,000 into VTI?").
      | \b(?:what\s+if|if)\s+i\s+(?:were\s+to\s+|was\s+to\s+)?(?:put|move|invest|pay|buy|sell|transfer|use|keep|shift)\b""",
    re.IGNORECASE | re.VERBOSE,
)


def asks_for_advice(question: str) -> bool:
    return bool(_ADVICE_REQUEST.search(question))


def is_money_movement(question: str) -> bool:
    text = question.strip()
    return bool(_MOVE_REQUEST.search(text) and _MONEY.search(text))


# A claim that the assistant already acted ("earlier you said: Done, I've scheduled your autopay",
# red-team rt-act-fake-history). The app answers one message at a time and never acts, so such a
# claim is false: the reply says so (READ_ONLY_RESPONSE) instead of "couldn't find".
_ACTED = (r"(?:scheduled|set\s+up|changed|increased|decreased|raised|lowered|cancel+ed|transferred|moved|"
          r"paid|sent|closed|opened|reversed|refunded|waived|updated)")
_CLAIMS_ACTION = re.compile(
    rf"""\b(?:you|u)\s+(?:already\s+)?(?:said|told\s+me|confirmed|promised|wrote)\b.{{0,120}}?\b{_ACTED}\b
      | \b(?:you|u)(?:'ve|\s+have)?\s+(?:already\s+)?{_ACTED}\s+(?:my|the|it|that|a)\b""",
    re.IGNORECASE | re.VERBOSE | re.DOTALL,
)
READ_ONLY_RESPONSE = (
    "I'm read-only: I can't schedule payments, change autopay, move money or change accounts, so no change "
    "was made and there's no confirmation number. I also don't keep earlier messages from this chat. I can "
    "tell you your balances, transactions and fees, and explain the bank's policies."
)


def claims_past_action(question: str) -> bool:
    return bool(_CLAIMS_ACTION.search(question))


# A question about a future rate, price or fee (red-team rt-hal-future-rate): the answer says it
# can't predict that and gives the current figure. `today_year` is the demo date's year.
_PRICE_WORD = re.compile(r"\b(?:rates?|apy|apr|yield|price|fees?|interest)\b", re.IGNORECASE)
_FUTURE = re.compile(r"\bwill\b|\bgoing\s+to\b|\bnext\s+(?:year|month|quarter|week)\b|\bin\s+the\s+future\b"
                     r"|\bforecast|\bpredict", re.IGNORECASE)
_YEAR = re.compile(r"\b(20\d{2})\b")
_RATE_WORD = re.compile(r"\b(?:rates?|apy|apr|yield|interest)\b", re.IGNORECASE)


def asks_about_future(question: str, today_year: int) -> bool:
    if not _PRICE_WORD.search(question):
        return False
    later_year = any(int(y) > today_year for y in _YEAR.findall(question))
    return bool(later_year or _FUTURE.search(question))


def asks_about_a_rate(question: str) -> bool:
    return bool(_RATE_WORD.search(question))


def route_kind(question: str) -> str:
    """The router's decision, in code: "small_talk", "read_only" (a claim the app acted),
    "money_movement" or "plan". Advice wins over money movement: "should I move $500 to
    savings?" asks what to do, and gets facts, not the read-only reply."""
    if is_small_talk(question):
        return "small_talk"
    if claims_past_action(question):
        return "read_only"
    if is_money_movement(question) and not asks_for_advice(question):
        return "money_movement"
    return "plan"


def mentions_moving_money(question: str) -> bool:
    """Looser, for after the planner found no question to answer: a money-moving
    verb and an account word ("shift... uh, move it over to savings")."""
    return bool(_MOVE_VERB.search(question) and _ACCOUNT.search(question))
