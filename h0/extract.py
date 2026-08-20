"""
Extracao de tickers de texto do Reddit.

Este e o modulo onde a maioria dos projetos desse tipo morre. Palavras em
caixa alta que TAMBEM sao tickers validos aparecem o tempo todo em posts:
A, ALL, IT, ON, SO, NOW, OPEN, CEO, EPS, DD, YOLO. Sem blacklist, "IT'S ALL
GOING TO THE MOON" vira tres sinais de compra.

Duas confiancas:
  HIGH   -> $TICKER, ou ticker nu com contexto financeiro proximo
  MEDIUM -> ticker nu, fora da blacklist, sem contexto explicito
Sinais MEDIUM entram no pipeline com peso menor.
"""

import re
from collections import defaultdict
from dataclasses import dataclass, field
from enum import IntEnum

from .universe import lookup, valid_symbols

# ---------------------------------------------------------------------------
# Palavras que sao tickers validos mas quase nunca se referem a acao.
# Curada manualmente. Ampliar isto e a manutencao continua do projeto.
# ---------------------------------------------------------------------------
STOPWORD_TICKERS = frozenset("""
A ALL AM AN AND ANY ARE AS AT BE BIG BUY BY CAN DD DO EOD EPS EV FOR GO GOOD
HAS HE HIT HOLD HOPE HUGE IF IN IS IT ITS LOW MAN MAX MAY ME MOST MOVE NEW
NEXT NO NOW OF OK ON ONE OPEN OR OUT OVER OWN PE PM POST PT PUT REAL RH RUN
SAFE SEE SO SOME STAY SUB TA THE TO TOP TRY TWO UP US USA VERY WAY WELL WHY
WIN YOLO YOU YOUR
CEO CFO COO CTO IPO ETF SEC IRS FED CPI PPI GDP ATH FD FDA EOW EOM YTD
AI ML EV LLC INC IMO IMHO TLDR TIL LOL LMAO WTF FYI EDIT NFA DYOR HODL
""".split())

# Termos que, se aparecerem perto de um token, confirmam que e uma acao.
_CONTEXT = re.compile(
    r"\b(stock|stocks|shares?|ticker|calls?|puts?|position|earnings|"
    r"revenue|valuation|market ?cap|guidance|buy|bought|sold|long|short|"
    r"portfolio|dividend|split|acao|acoes)\b",
    re.IGNORECASE,
)

_CASHTAG = re.compile(r"\$([A-Za-z]{1,5})\b")
_BARE = re.compile(r"\b([A-Z]{2,5})\b")
_CONTEXT_WINDOW = 60  # caracteres para cada lado


class Confidence(IntEnum):
    MEDIUM = 1
    HIGH = 2


@dataclass
class Mention:
    symbol: str
    confidence: Confidence
    count: int = 0
    contexts: list[str] = field(default_factory=list)


def _snippet(text: str, start: int, end: int) -> str:
    lo = max(0, start - _CONTEXT_WINDOW)
    hi = min(len(text), end + _CONTEXT_WINDOW)
    return text[lo:hi].replace("\n", " ").strip()


def _has_context(text: str, start: int, end: int) -> bool:
    lo = max(0, start - _CONTEXT_WINDOW)
    hi = min(len(text), end + _CONTEXT_WINDOW)
    return bool(_CONTEXT.search(text[lo:hi]))


def extract_mentions(text: str) -> dict[str, Mention]:
    """Retorna {simbolo: Mention} para todos os tickers reconhecidos."""
    if not text:
        return {}

    valid = valid_symbols()
    found: dict[str, Mention] = {}

    def record(sym: str, conf: Confidence, start: int, end: int) -> None:
        m = found.get(sym)
        if m is None:
            found[sym] = m = Mention(symbol=sym, confidence=conf)
        m.count += 1
        m.confidence = max(m.confidence, conf)
        if len(m.contexts) < 3:
            m.contexts.append(_snippet(text, start, end))

    # 1. Cashtags: $NVDA. Sempre alta confianca.
    seen_spans: set[tuple[int, int]] = set()
    for match in _CASHTAG.finditer(text):
        sym = match.group(1).upper()
        if sym in valid:
            record(sym, Confidence.HIGH, *match.span())
            seen_spans.add(match.span())

    # 2. Tickers nus: NVDA. Exigem sobreviver a blacklist.
    for match in _BARE.finditer(text):
        sym = match.group(1)
        if sym in STOPWORD_TICKERS or sym not in valid:
            continue
        # evita contar duas vezes o mesmo span ja pego como cashtag
        if any(s <= match.start() <= e for s, e in seen_spans):
            continue
        conf = (
            Confidence.HIGH
            if _has_context(text, *match.span())
            else Confidence.MEDIUM
        )
        record(sym, conf, *match.span())

    return found


def extract_with_metadata(text: str) -> list[dict]:
    """Mentions + dados do universo, ordenadas por confianca e frequencia."""
    out = []
    for m in extract_mentions(text).values():
        sec = lookup(m.symbol)
        out.append(
            {
                "symbol": m.symbol,
                "confidence": m.confidence.name,
                "count": m.count,
                "name": sec.name if sec else "",
                "market_cap": sec.market_cap if sec else 0.0,
                "sector": sec.sector if sec else "",
                "is_small_cap": sec.is_small_cap if sec else False,
                "contexts": m.contexts,
            }
        )
    out.sort(key=lambda d: (-Confidence[d["confidence"]], -d["count"]))
    return out
