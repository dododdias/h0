"""
Ingestao via SEC EDGAR - etapa 2' (ver CLAUDE.md secao 11).

Pipeline: ticker -> CIK (registry.resolve_cik) -> lista de 10-Ks
(registry.recent_filings) -> documento HTML (fetch_document, cacheado) ->
secao Item 7/MD&A (extract_item7).

ARMADILHA CRITICA - look-ahead bias: a data de evento de um filing e
`acceptance_datetime` (quando ficou publico), NUNCA `report_date` (fim do
periodo fiscal coberto). Um 10-K do ano fiscal encerrado em setembro pode
ser aceito só em novembro - usar a data de setembro como entrada do backtest
e negociar com informacao que ainda nao era publica. `FilingMeta` (em
registry.py) carrega os dois campos separados de proposito; use sempre
`acceptance_datetime`.

EXTRACAO DO ITEM 7 E IRREGULAR - MEDIDO, NAO PRESUMIDO. Testei ao vivo contra
10-Ks reais de 6 empresas antes de escrever a versao final do heuristico:

  AAPL - OK   (titulo na mesma linha que "Item 7.", separado por \\xa0)
  KO   - OK   (mesmo padrao, maiusculas)
  MSFT - OK   (mesmo padrao, mas separado por espaco comum, nao \\xa0 -
               por isso o heuristico nao exige \\xa0 especificamente, so
               "ha texto de titulo real na mesma linha")
  JPM  - FALHA (span_too_short) - o Item 7 do 10-K do JPMorgan e um
               parágrafo de UMA linha que INCORPORA POR REFERENCIA a MD&A
               de outro lugar do documento, nao contem o texto inline. Isto
               nao e um bug do regex - e uma estrutura de documento
               genuinamente diferente (comum em bancos grandes), fora do
               escopo desta v1.
  WMT  - FALHA (header_not_found) - o \\xa0 fica ENTRE "ITEM" e "7"
               ("ITEM\\xa07.") em vez de depois do ponto, e o titulo real
               fica 3-4 linhas depois do cabecalho, nao na mesma linha.

Cobertura medida: **3 de 5 nesta amostra** (mais AAPL do prototipo = 4 de 6).
NAO estenda o universo antes de rodar demo_edgar.py contra uma amostra maior
e reportar a taxa de novo - ver CLAUDE.md secao 11, "nao faca".
"""

import os
import re
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime

from bs4 import BeautifulSoup

from h0 import registry
from h0.registry import FilingMeta, SEC_CONTACT_ENV
from h0.universe import Security, load_universe

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
DB_PATH = os.path.join(DATA_DIR, "edgar_cache.sqlite")

ARCHIVES_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/{doc}"

# Escopo inicial deliberadamente estreito (CLAUDE.md secao 11): so 10-K,
# so ~200 empresas, so um recorte de datas.
DEFAULT_FORM = "10-K"
DEFAULT_UNIVERSE_SIZE = 200

# Palavras minimas no texto extraido pra contar como sucesso, nao um
# cabecalho vazio ou uma referencia cruzada de uma linha (caso JPM acima).
MIN_ITEM7_WORDS = 150


# ---------------------------------------------------------------------------
# Universo - proxy por market cap, NAO composicao historica do S&P 500
# ---------------------------------------------------------------------------

def build_universe(n: int = DEFAULT_UNIVERSE_SIZE) -> list[Security]:
    """As `n` maiores empresas por market cap em universe.py, HOJE.

    LIMITACAO DECLARADA (CLAUDE.md secao 11): isto NAO e a composicao do
    S&P 500 num ponto no tempo - e uma lista de maiores empresas atuais.
    Uma empresa que era grande em 2015 e encolheu ou faliu desde entao pode
    nao entrar aqui, o que reintroduz uma forma de vies de selecao parente
    do survivorship bias da etapa 3. Documentar isso ao reportar resultados
    da etapa 4, nao só aqui.
    """
    securities = [s for s in load_universe().values() if s.market_cap > 0]
    securities.sort(key=lambda s: s.market_cap, reverse=True)
    return securities[:n]


# ---------------------------------------------------------------------------
# Lista de 10-Ks - repassa pra registry.py, que ja cuida do throttle/cache
# ---------------------------------------------------------------------------

def list_10k_filings(symbol: str, start: date | None = None, end: date | None = None) -> list[FilingMeta]:
    """10-Ks do ticker, filtrados por `acceptance_datetime` (nao report_date -
    ver armadilha critica no docstring do modulo). None em start/end = sem
    limite naquele lado.
    """
    filings = registry.recent_filings(symbol, form=DEFAULT_FORM)
    out = []
    for f in filings:
        if f.acceptance_datetime is None:
            continue
        d = f.acceptance_datetime.date()
        if start and d < start:
            continue
        if end and d > end:
            continue
        out.append(f)
    return sorted(out, key=lambda f: f.acceptance_datetime)


# ---------------------------------------------------------------------------
# Documento - cache em sqlite (HTML pode passar de 1-2MB por filing)
# ---------------------------------------------------------------------------

def _conn() -> sqlite3.Connection:
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """CREATE TABLE IF NOT EXISTS documents (
            accession_number TEXT PRIMARY KEY,
            html TEXT NOT NULL,
            fetched_at TEXT NOT NULL
        )"""
    )
    return conn


def invalidate(accession_number: str | None = None) -> None:
    conn = _conn()
    try:
        if accession_number:
            conn.execute("DELETE FROM documents WHERE accession_number = ?", (accession_number,))
        else:
            conn.execute("DELETE FROM documents")
        conn.commit()
    finally:
        conn.close()


def fetch_document(filing: FilingMeta) -> str | None:
    """HTML bruto do documento primario do filing, cacheado indefinidamente
    (filings publicados nao mudam de conteudo - ao contrario do preco
    ajustado em prices.py, aqui nao ha TTL). None se H0_SEC_CONTACT nao
    configurada ou a busca falhar.
    """
    contact = os.environ.get(SEC_CONTACT_ENV)
    if not contact:
        return None

    conn = _conn()
    try:
        row = conn.execute(
            "SELECT html FROM documents WHERE accession_number = ?",
            (filing.accession_number,),
        ).fetchone()
        if row:
            return row[0]

        accession = filing.accession_number.replace("-", "")
        url = ARCHIVES_URL.format(cik=filing.cik, accession=accession, doc=filing.primary_document)
        resp = registry.sec_get(
            url,
            headers={"User-Agent": f"h0-research personal non-commercial ({contact})"},
            timeout=30,
        )
        if resp.status_code != 200:
            return None
        html = resp.text
        conn.execute(
            "INSERT OR REPLACE INTO documents VALUES (?, ?, ?)",
            (filing.accession_number, html, datetime.now().isoformat()),
        )
        conn.commit()
        return html
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Extracao do Item 7 (MD&A)
# ---------------------------------------------------------------------------

@dataclass
class ExtractResult:
    ok: bool
    text: str | None
    word_count: int
    reason: str | None  # None se ok=True; motivo especifico se ok=False


# "Item" + numero (7, 7A ou 8), tolerando \xa0 tanto entre "item" e o
# numero (formato WMT) quanto depois do ponto (formato AAPL/KO) - so nao
# tolera title na PROXIMA linha (isso e o que distingue um cabecalho real
# de uma entrada de indice, ver docstring do modulo).
_ITEM_RE = re.compile(r'^\s*item[\s\xa0]*(7a|7|8)\b[.\s\xa0]*', re.IGNORECASE)


def _header_candidates(lines: list[str], item_num: str) -> list[int]:
    out = []
    for i, line in enumerate(lines):
        m = _ITEM_RE.match(line)
        if not m or m.group(1).lower() != item_num:
            continue
        rest = line[m.end():].strip()
        # cabecalho de indice (TOC) e "Item 7." sozinho, com o titulo numa
        # linha separada (e um numero de pagina logo depois). Cabecalho de
        # verdade tem o titulo na MESMA linha.
        if len(rest) > 15 and re.match(r"[A-Za-z]", rest):
            out.append(i)
    return out


def extract_item7(html: str) -> ExtractResult:
    """Extrai o texto de Item 7 (MD&A) de um 10-K. Heuristico, nao parser
    formal - ver taxa de sucesso medida no docstring do modulo.

    Estrategia: acha todos os candidatos a cabecalho real de "Item 7" e de
    fronteira ("Item 7A" ou "Item 8"), pareia cada "Item 7" com a proxima
    fronteira depois dele, e escolhe o par que produz o maior trecho - o
    indice/referencias cruzadas produzem trechos curtos, o MD&A de verdade
    e sempre longo. Depois disso ainda exige um minimo de palavras
    (MIN_ITEM7_WORDS) pra rejeitar casos como o do JPM (ver docstring): um
    "Item 7" real, mas que so incorpora por referencia texto de outro
    lugar, sem conteudo inline.
    """
    soup = BeautifulSoup(html, "html.parser")
    lines = soup.get_text("\n").split("\n")

    sevens = _header_candidates(lines, "7")
    boundaries = sorted(_header_candidates(lines, "7a") + _header_candidates(lines, "8"))
    if not sevens:
        return ExtractResult(False, None, 0, "header_not_found")

    best = None
    for s in sevens:
        nexts = [b for b in boundaries if b > s]
        if not nexts:
            continue
        e = nexts[0]
        span = e - s
        if best is None or span > best[2]:
            best = (s, e, span)
    if best is None:
        return ExtractResult(False, None, 0, "boundary_not_found")

    start, end, _ = best
    text = "\n".join(lines[start + 1:end]).strip()
    word_count = len(text.split())
    if word_count < MIN_ITEM7_WORDS:
        return ExtractResult(False, text, word_count, "span_too_short")
    return ExtractResult(True, text, word_count, None)
