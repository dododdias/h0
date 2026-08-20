"""
Classificacao de qualidade de post.

Baseado no achado central de Bradley, Hanousek, Jame & Xiao (Review of
Financial Studies, 2024): relatorios de due diligence enfatizando FUNDAMENTOS
previam retornos no periodo pre-GME, enquanto relatorios enfatizando PRESSAO
DE PRECO (short squeeze, gamma, short interest) nao previam - e a queda de
informatividade pos-GME se concentrou exatamente nesses.

Posts nao-research (memes, brags de ganho) nunca tiveram poder preditivo.

Portanto o pipeline nao pontua "quanto se fala" e sim "que tipo de coisa se
fala". Tres eixos independentes:

  fundamentals_score  -> densidade de linguagem de fundamentos
  pressure_score      -> densidade de linguagem de pressao de preco
  effort_score        -> o post e pesquisa ou e um one-liner?

research_score combina os tres. Alto = DD substantiva de fundamentos.
Negativo = hype.
"""

import re
from dataclasses import dataclass, asdict

# ---------------------------------------------------------------------------
# Lexicos. Derivados da descricao do dicionario usado no paper, ampliados.
# ---------------------------------------------------------------------------
FUNDAMENTALS_UNI = frozenset("""
earnings revenue revenues margin margins ebitda ebit profitability fcf
leverage guidance outlook valuation multiple peg roic roe roa
growth cagr backlog bookings tam addressable moat
churn retention arr mrr capex opex inventory
dilution buyback dividend payout segment subsidiary
prospectus quarterly annual filing filings 10-k 10-q 8-k
insider institutional catalyst thesis headwinds tailwinds cyclical secular
comps amortization depreciation goodwill covenant refinancing
""".split())

FUNDAMENTALS_BI = frozenset([
    "cash flow", "free cash", "balance sheet", "book value", "operating income",
    "net income", "gross margin", "operating margin", "profit margin",
    "market share", "pricing power", "unit economics", "competitive advantage",
    "track record", "insider ownership", "annual report", "same store",
    "store visits", "revenue growth", "earnings growth", "customer concentration",
    "total addressable", "return on", "debt load", "interest coverage",
])

PRESSURE_UNI = frozenset("""
squeeze squeezing squeezed shorted ftd ftds
gamma theta vega otm itm
moon mooning moonshot rocket rockets tendies apes
hodl bagholder bagholders yolo yoloed lotto lottos
parabolic hedgies citadel
""".split())

PRESSURE_BI = frozenset([
    "short interest", "short squeeze", "gamma squeeze", "gamma ramp",
    "diamond hands", "paper hands", "to the", "the moon", "max pain",
    "iv crush", "naked short", "ladder attack", "buy the", "the dip",
    "send it", "lets go", "retail army", "float is", "locked up",
    "printing money", "money printer",
])

# Numeros que parecem financeiros: $1.2B, 45%, 3.2x, 12.5M
_FINANCIAL_NUM = re.compile(
    r"(\$\s?\d[\d,.]*\s?[bmk]?\b)|(\b\d[\d,.]*\s?%)|(\b\d+(\.\d+)?x\b)",
    re.IGNORECASE,
)
_SEC_LINK = re.compile(r"sec\.gov|edgar|investor\.[a-z0-9-]+\.com", re.IGNORECASE)
_EMOJI = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF]"
)
_WORD = re.compile(r"[a-zA-Z][a-zA-Z'-]+")

# Pesos do research_score. Ajustaveis - o backtest e quem decide os finais.
W_FUNDAMENTALS = 1.0
W_PRESSURE = -1.2   # penaliza mais do que premia: a evidencia pos-GME e clara
W_EFFORT = 0.8


@dataclass
class PostScore:
    word_count: int
    fundamentals_hits: int
    pressure_hits: int
    fundamentals_score: float
    pressure_score: float
    effort_score: float
    research_score: float
    financial_numbers: int
    has_sec_link: bool
    emoji_count: int
    label: str

    def to_dict(self) -> dict:
        return asdict(self)


def _lexicon_hits(words: list[str], uni: frozenset, bi: frozenset) -> int:
    """Conta unigramas e bigramas, cada lexico com sua propria lista."""
    hits = sum(1 for w in words if w in uni)
    hits += sum(1 for a, b in zip(words, words[1:]) if f"{a} {b}" in bi)
    return hits


# Piso de palavras para o calculo de densidade. Sem isso, um post de 10
# palavras com 1 acerto marca densidade 10x maior que uma DD de 1000
# palavras com 50 acertos - o que e ruido, nao sinal.
MIN_WORDS_FOR_DENSITY = 80


def score_post(title: str, body: str) -> PostScore:
    text = f"{title}\n{body}".strip()
    words = [w.lower() for w in _WORD.findall(text)]
    wc = len(words)

    f_hits = _lexicon_hits(words, FUNDAMENTALS_UNI, FUNDAMENTALS_BI)
    p_hits = _lexicon_hits(words, PRESSURE_UNI, PRESSURE_BI)
    fin_nums = len(_FINANCIAL_NUM.findall(text))
    sec_link = bool(_SEC_LINK.search(text))
    emojis = len(_EMOJI.findall(text))

    # Densidade por 100 palavras, com piso para nao inflar posts curtos.
    denom = max(wc, MIN_WORDS_FOR_DENSITY) / 100
    fundamentals_score = f_hits / denom
    pressure_score = p_hits / denom

    # Esforco: extensao, numeros financeiros, fonte primaria, pouco emoji.
    effort = 0.0
    if wc >= 150:
        effort += 1.0
    if wc >= 500:
        effort += 1.0
    effort += min(fin_nums, 6) * 0.4
    if sec_link:
        effort += 1.5
    effort -= min(emojis, 10) * 0.3
    effort_score = max(effort, -3.0)

    research_score = (
        W_FUNDAMENTALS * fundamentals_score
        + W_PRESSURE * pressure_score
        + W_EFFORT * effort_score
    )

    if research_score >= 6:
        label = "deep_research"
    elif research_score >= 2.5:
        label = "research"
    elif research_score >= 0:
        label = "casual"
    else:
        label = "hype"

    return PostScore(
        word_count=wc,
        fundamentals_hits=f_hits,
        pressure_hits=p_hits,
        fundamentals_score=round(fundamentals_score, 2),
        pressure_score=round(pressure_score, 2),
        effort_score=round(effort_score, 2),
        research_score=round(research_score, 2),
        financial_numbers=fin_nums,
        has_sec_link=sec_link,
        emoji_count=emojis,
        label=label,
    )


# ---------------------------------------------------------------------------
# score_filing() - etapa 2' (CLAUDE.md secao 11). Scorer separado, NAO um
# parametro a mais de score_post().
#
# A hipotese revisada nao e a mesma pergunta com outra fonte: filings nao
# tem linguagem de "short squeeze" pra pontuar como pressao de preco, e o
# dicionario Loughran-McDonald (LM) e um lexico de SENTIMENTO
# (negativo/positivo/incerteza), nao de fundamentos-vs-pressao. O
# mapeamento e:
#
#   fundamentals_score -> especificidade: reaproveita _FINANCIAL_NUM (ja
#     testado em score_post) - densidade de numeros financeiros concretos.
#   pressure_score     -> vagueza: LM uncertainty + modais fracos
#     (LMLexicon.vagueness) - o analogo honesto do hype num documento
#     formal, onde ninguem escreve "to the moon".
#   effort_score       -> REMOVIDO. Filing tem formato obrigatorio;
#     extensao nao sinaliza esforco como um post de forum sinaliza.
# ---------------------------------------------------------------------------

W_VAGUENESS = -1.0  # simetrico por enquanto - chute fundamentado, nao calibrado (mesma ressalva de W_PRESSURE)


@dataclass
class FilingScore:
    word_count: int
    specificity_hits: int
    vagueness_hits: int
    specificity_score: float
    vagueness_score: float
    tone_score: float  # W_FUNDAMENTALS*specificity + W_VAGUENESS*vagueness - PROVISORIO, ver ressalva acima

    def to_dict(self) -> dict:
        return asdict(self)


def score_filing(text: str, lexicon) -> FilingScore:
    """Pontua um trecho de filing (ex.: Item 7 extraido por h0/edgar.py) em
    especificidade vs. vagueza. `lexicon` e um LMLexicon (h0/lexicon_lm.py).

    Os dois eixos ficam separados no retorno - `tone_score` e uma
    combinacao de conveniencia, nao a decisao final (mesma regra do
    scorer de posts: nao colapse os eixos antes do estagio final).
    """
    words = [w.lower() for w in _WORD.findall(text)]
    wc = len(words)

    specificity_hits = len(_FINANCIAL_NUM.findall(text))
    vagueness_hits = sum(1 for w in words if w in lexicon.vagueness)

    denom = max(wc, MIN_WORDS_FOR_DENSITY) / 100
    specificity_score = specificity_hits / denom
    vagueness_score = vagueness_hits / denom

    tone_score = W_FUNDAMENTALS * specificity_score + W_VAGUENESS * vagueness_score

    return FilingScore(
        word_count=wc,
        specificity_hits=specificity_hits,
        vagueness_hits=vagueness_hits,
        specificity_score=round(specificity_score, 2),
        vagueness_score=round(vagueness_score, 2),
        tone_score=round(tone_score, 2),
    )
