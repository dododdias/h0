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

EXTRACAO DO ITEM 7 E IRREGULAR - MEDIDO, NAO PRESUMIDO, EM DUAS RODADAS.

Rodada 1 (10 empresas, heuristico "titulo tem que estar na MESMA linha que
o cabecalho"): 5/10. Investigando as falhas descobri que nao eram um
problema de conteudo - eram um artefato do BeautifulSoup: em WMT, GOOGL,
AMZN e PG, tags inline entre "Item 7." e o titulo faziam o get_text(\"\\n\")
quebrar os dois em linhas separadas, mesmo sem quebra visual no documento
original. O sinal de verdade pra distinguir cabecalho real de entrada de
indice nao e "titulo na mesma linha" - e **o que vem DEPOIS do titulo**:
indice tem um numero de pagina isolado logo em seguida; cabecalho real tem
prosa. Corrigido em `_header_candidates()`, que agora aceita titulo na
mesma linha OU na proxima, e so rejeita se a linha seguinte ao titulo for
um numero de pagina isolado.

Rodada 2 (mesmas 10 empresas, heuristico corrigido): **9/10.** Unica falha
remanescente: JPM (`span_too_short`) - o Item 7 do JPMorgan e um paragrafo
de UMA linha que INCORPORA POR REFERENCIA a MD&A de outro lugar do
documento, sem conteudo inline. Isto nao e bug de regex - e convencao do
setor financeiro inteiro (relatorio anual combinado, MD&A no "Financial
Review" fora da numeracao de Item), nao corrigivel com parsing melhor.

Rodada 3 - TAXA POR SETOR, MEDIDA CONTRA 64 EMPRESAS EM 11 SETORES (ver
CLAUDE.md secao 11 pra tabela completa e a decisao por setor):

  Achado adicional relevante: uma fracao grande dos "SEM_FILINGS" nao eram
  falha nenhuma - eram EMISSORES PRIVADOS ESTRANGEIROS (TSM, TM, NVS, HSBC,
  RY, SHEL, BHP, TTE, BUD, SONY, RIO, AEM, BN), que reportam sob 20-F/6-K,
  nunca 10-K. Isso e elegibilidade de escopo (so 10-K nesta v1), nao
  qualidade de extracao - `is_probable_foreign_filer()` detecta e
  `build_universe()` os exclui por padrao.

  Financas mediu 50% (2/4 domesticos), e o motivo NAO e ruido de amostra -
  e a mesma razao estrutural do JPM (MD&A incorporada por referencia e
  convencao do setor). **`EXCLUDED_SECTORS` exclui Finance por padrao.**
  Outros setores com amostra pequena (Energy n=2, Real Estate n=3) ficam
  sinalizados como "amostra insuficiente" - nao decida exclusao neles sem
  medir de novo com mais empresas.

NAO reabra o heuristico de extracao sem rodar demo_edgar.py primeiro e
reportar a taxa de novo - ver CLAUDE.md secao 11, "nao faca".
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

# Formularios de emissor privado estrangeiro (foreign private issuer) - 20-F
# e 40-F sao o equivalente ao 10-K anual, mas sob um regime de divulgacao
# diferente; 6-K e o equivalente ao 8-K. Nenhum deles e 10-K, entao ficam
# fora do escopo desta v1 (ver docstring do modulo, "achado adicional").
FOREIGN_FILER_FORMS = frozenset({"20-F", "40-F", "6-K"})

# Setores excluidos do universo POR PADRAO, com motivo medido - nao chute.
# Financas: taxa de extracao medida em 50% (2/4 domesticos, amostra de 64
# empresas/11 setores - ver docstring do modulo), e a causa NAO e ruido de
# parsing: bancos grandes incorporam a MD&A por referencia a um "Financial
# Review" fora da numeracao padrao de Item (ver caso JPM). E convencao do
# setor, nao bug - a saida correta e excluir por design e declarar, nao
# tentar consertar com mais regex (isso geraria extracao parcial errada,
# que e pior que ausencia limpa).
EXCLUDED_SECTORS = frozenset({"Finance"})


# ---------------------------------------------------------------------------
# Universo - proxy por market cap, NAO composicao historica do S&P 500
# ---------------------------------------------------------------------------

def is_probable_foreign_filer(symbol: str) -> bool:
    """True se o ticker tem filings recentes mas nenhum 10-K e ao menos um
    formulario de emissor privado estrangeiro (20-F/40-F/6-K). Isto e uma
    questao de ELEGIBILIDADE (regime de divulgacao diferente), nao de
    qualidade de extracao - nao conte como falha de extract_item7() na
    taxa medida, conte como fora de escopo.
    """
    filings = registry.recent_filings(symbol)
    if not filings:
        return False
    forms = {f.form for f in filings}
    has_10k = any(f.startswith("10-K") for f in forms)
    return not has_10k and bool(forms & FOREIGN_FILER_FORMS)


def build_universe(
    n: int = DEFAULT_UNIVERSE_SIZE,
    exclude_sectors: frozenset[str] = EXCLUDED_SECTORS,
) -> list[Security]:
    """As `n` maiores empresas por market cap em universe.py, HOJE, menos os
    setores em `exclude_sectors` (Finance por padrao - ver EXCLUDED_SECTORS).

    Passe exclude_sectors=frozenset() pra desligar o filtro (ex.: pra medir
    a taxa de extracao de um setor excluido e decidir se ele deveria
    continuar excluido).

    LIMITACAO DECLARADA (CLAUDE.md secao 11): isto NAO e a composicao do
    S&P 500 num ponto no tempo - e uma lista de maiores empresas atuais.
    Uma empresa que era grande em 2015 e encolheu ou faliu desde entao pode
    nao entrar aqui, o que reintroduz uma forma de vies de selecao parente
    do survivorship bias da etapa 3. Documentar isso ao reportar resultados
    da etapa 4, nao só aqui.

    NAO filtra emissores privados estrangeiros aqui (isso exigiria uma
    chamada de rede por empresa so pra montar o universo) - use
    is_probable_foreign_filer() no momento de processar cada empresa e
    trate separadamente de uma falha de extracao real.
    """
    securities = [
        s for s in load_universe().values()
        if s.market_cap > 0 and s.sector not in exclude_sectors
    ]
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
# numero (formato WMT) quanto depois do ponto (formato AAPL/KO).
_ITEM_RE = re.compile(r'^\s*item[\s\xa0]*(7a|7|8)\b[.\s\xa0]*', re.IGNORECASE)
# numero de pagina isolado (as vezes numeral romano no preambulo do 10-K).
_PAGE_NUM_RE = re.compile(r'^[ivxlcdm\d]{1,6}$', re.IGNORECASE)


def _is_title_text(line: str) -> bool:
    line = line.strip()
    return len(line) > 15 and bool(re.match(r"[A-Za-z]", line))


def _header_candidates(lines: list[str], item_num: str) -> list[tuple[int, int]]:
    """Devolve [(indice_do_cabecalho, indice_onde_conteudo_comeca), ...].

    O titulo pode estar na MESMA linha que "Item 7." (AAPL, KO) ou na
    PROXIMA (WMT, GOOGL, AMZN, PG - BeautifulSoup as vezes quebra
    cabecalho e titulo em linhas separadas por causa de tags inline entre
    os dois, mesmo quando visualmente estao juntos). O que distingue um
    cabecalho de verdade de uma entrada de indice nao e a posicao do
    titulo, e sim o que vem DEPOIS dele: indice tem um numero de pagina
    isolado logo em seguida; cabecalho de verdade tem conteudo de prosa.
    """
    out = []
    for i, line in enumerate(lines):
        m = _ITEM_RE.match(line)
        if not m or m.group(1).lower() != item_num:
            continue
        rest = line[m.end():].strip()
        if _is_title_text(rest):
            title_end = i
        elif i + 1 < len(lines) and _is_title_text(lines[i + 1]):
            title_end = i + 1
        else:
            continue  # nem a linha nem a proxima tem titulo - nao e cabecalho

        j = title_end + 1
        while j < len(lines) and not lines[j].strip():
            j += 1
        if j < len(lines) and _PAGE_NUM_RE.match(lines[j].strip()):
            continue  # numero de pagina logo depois do titulo = entrada de indice

        out.append((i, title_end + 1))
    return out


def extract_item7(html: str) -> ExtractResult:
    """Extrai o texto de Item 7 (MD&A) de um 10-K. Heuristico, nao parser
    formal - ver taxa de sucesso medida no docstring do modulo.

    Estrategia: acha todos os candidatos a cabecalho real de "Item 7" e de
    fronteira ("Item 7A" ou "Item 8") - ja filtrando entradas de indice em
    _header_candidates - e pareia cada "Item 7" com a proxima fronteira
    depois dele, escolhendo o par que produz o maior trecho (referencias
    cruzadas remanescentes produzem trechos curtos; o MD&A de verdade e
    sempre longo). Depois disso ainda exige um minimo de palavras
    (MIN_ITEM7_WORDS) pra rejeitar casos como o do JPM (ver docstring): um
    "Item 7" real, mas que so incorpora por referencia texto de outro
    lugar, sem conteudo inline.
    """
    soup = BeautifulSoup(html, "html.parser")
    lines = soup.get_text("\n").split("\n")

    sevens = _header_candidates(lines, "7")
    boundaries = sorted(h for h, _ in _header_candidates(lines, "7a") + _header_candidates(lines, "8"))
    if not sevens:
        return ExtractResult(False, None, 0, "header_not_found")

    best = None
    for header_idx, content_start in sevens:
        nexts = [b for b in boundaries if b > header_idx]
        if not nexts:
            continue
        e = nexts[0]
        span = e - content_start
        if best is None or span > best[2]:
            best = (content_start, e, span)
    if best is None:
        return ExtractResult(False, None, 0, "boundary_not_found")

    start, end, _ = best
    text = "\n".join(lines[start:end]).strip()
    word_count = len(text.split())
    if word_count < MIN_ITEM7_WORDS:
        return ExtractResult(False, text, word_count, "span_too_short")
    return ExtractResult(True, text, word_count, None)
