"""
Registro de existencia e identidade de tickers - tenta fechar parte do buraco
de survivorship bias documentado em h0/prices.py item 3 (yfinance purga o
historico inteiro de simbolos realmente falidos, entao a falencia real cai
em NO_DATA em vez de DELISTED).

Tres fontes, tres propositos bem diferentes - nao confunda uma com a outra:

1. Alpha Vantage LISTING_STATUS -> confirma que um ticker EXISTIU e quando
   foi deslistado, mesmo quando o yfinance ja nao tem preco nenhum. NAO
   devolve preco - so evita o descarte silencioso de sinais sobre empresas
   que realmente faliram.

   COBERTURA TESTADA EMPIRICAMENTE, NAO PRESUMIDA: rodei os 14 tickers do
   item 3 de prices.py contra o dataset de delistados da Alpha Vantage.
   Achou 3 (NKLA, GOEV, LOTZ). Nao achou 11, entre eles justamente SIVB,
   FRC e BBBY (a Bed Bath & Beyond original) - os tres casos que motivaram
   essa etapa. A hipotese mais provavel e que falencias com halt
   administrativo (FDIC, Capitulo 11 com cancelamento judicial de acao) nao
   passam pelo processo padrao de "delisting notice" de bolsa que alimenta
   esse dataset. **Trate isto como uma melhoria parcial, nao uma correcao.**
   Sinais sobre SIVB/FRC/BBBY continuam caindo em NO_DATA depois desta
   mudanca - nao adianta reabrir esse debate sem uma fonte nova.

2. SEC EDGAR company_tickers.json -> CIK atual de cada ticker. CIK e
   permanente por entidade e nunca e reciclado (ao contrario do simbolo).
   ESTE E UM SNAPSHOT ATUAL, NAO HISTORICO: da o CIK de quem detem o
   ticker HOJE, nao quem detinha na data do post. NAO resolve reuso de
   ticker retroativamente por si so (ex.: BBBY hoje = Beyond Inc, ex-
   Overstock; BBBY em 2022 = a Bed Bath & Beyond original que faliu - CIKs
   diferentes, e este lookup so enxerga o atual). Serve como chave de
   identidade para a etapa 4 comparar ao longo do tempo, nao como
   verificacao definitiva agora.

3. SEC EDGAR submissions (`filing_history`) -> confirma EXISTENCIA (nao
   morte) via historico de filings. Se ha um 10-Q/10-K/8-K etc. antes de
   post_date, a empresa existia como registrante ativo naquela data,
   independente de bolsa ou dataset de delisting. Isto NAO significa que ela
   morreu depois - so preenche a distincao entre "ticker que nunca existiu /
   erro de extracao" (descarta, sempre, nos dois limites) e "empresa real
   cujo preco eu nao consigo recuperar" (destino desconhecido - entra no
   calculo de limites da etapa 4, NAO e forcado a -100% aqui, porque
   confirmar existencia nao confirma falencia). Ver `Status.UNRECOVERABLE`
   em `prices.py`.

Todas as fontes sao opcionais e falham de forma silenciosa/graciosa: sem
ALPHAVANTAGE_API_KEY configurada, known_delisting() sempre devolve None
(prices.py cai de volta no comportamento antigo, documentado). resolve_cik()
e filing_history() nao exigem chave, mas exigem um User-Agent identificavel
(H0_SEC_CONTACT) - a SEC bloqueia (403) requisicoes sem isso.
"""

import json
import os
import sqlite3
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta

import requests

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
DB_PATH = os.path.join(DATA_DIR, "registry_cache.sqlite")

# ---------------------------------------------------------------------------
# Limitador de taxa compartilhado para *.sec.gov (data.sec.gov, www.sec.gov,
# efts.sec.gov contam pro mesmo limite de 10 req/s por IP). h0/edgar.py usa
# esta mesma funcao pros proprios domains do EDGAR, pra nao estourar o limite
# fazendo os dois modulos baterem na SEC ao mesmo tempo sem coordenacao.
# 0.12s em vez de 0.1s exato - a fronteira gera 429 de vez em quando.
# ---------------------------------------------------------------------------
_SEC_MIN_INTERVAL = 0.12
_last_sec_request = 0.0


def sec_get(url: str, **kwargs) -> requests.Response:
    """Wrapper de requests.get() com throttle pra qualquer dominio *.sec.gov.
    Usar SEMPRE em vez de requests.get() direto pra chamadas na SEC."""
    global _last_sec_request
    wait = _SEC_MIN_INTERVAL - (time.monotonic() - _last_sec_request)
    if wait > 0:
        time.sleep(wait)
    resp = requests.get(url, **kwargs)
    _last_sec_request = time.monotonic()
    return resp

# --- Alpha Vantage ----------------------------------------------------------
ALPHAVANTAGE_API_KEY_ENV = "ALPHAVANTAGE_API_KEY"
ALPHAVANTAGE_URL = "https://www.alphavantage.co/query"
# Muda pouco, e o free tier e limitado (25 requisicoes/dia por chave) - nao
# vale a pena buscar de novo com frequencia.
LISTING_STATUS_TTL_DAYS = 30

# --- SEC EDGAR ----------------------------------------------------------
SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_TICKERS_TTL_DAYS = 14
# A SEC exige um User-Agent que identifique quem faz a requisicao (fair
# access policy) - sem isso a resposta e 403. Configure H0_SEC_CONTACT com
# seu e-mail antes de usar resolve_cik(); sem isso o lookup e pulado.
SEC_CONTACT_ENV = "H0_SEC_CONTACT"


@dataclass
class DelistingRecord:
    symbol: str
    name: str
    exchange: str
    ipo_date: date | None
    delisting_date: date | None
    status: str  # "Active" | "Delisted"

    def existed_on(self, target: date) -> bool:
        """True se o ticker estava ativo (nao so listado, negociavel) em `target`."""
        if self.ipo_date and target < self.ipo_date:
            return False
        if self.delisting_date and target > self.delisting_date:
            return False
        return True


def _conn() -> sqlite3.Connection:
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """CREATE TABLE IF NOT EXISTS listing_status (
            symbol TEXT PRIMARY KEY,
            name TEXT, exchange TEXT,
            ipo_date TEXT, delisting_date TEXT, status TEXT
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS fetch_meta (
            source TEXT PRIMARY KEY, fetched_at TEXT NOT NULL
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS cik_map (
            symbol TEXT PRIMARY KEY, cik INTEGER NOT NULL, registrant_name TEXT
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS filing_history (
            cik INTEGER PRIMARY KEY,
            first_filing_date TEXT NOT NULL,
            last_filing_date TEXT NOT NULL,
            fetched_at TEXT NOT NULL
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS submissions_cache (
            cik INTEGER PRIMARY KEY,
            payload TEXT NOT NULL,
            fetched_at TEXT NOT NULL
        )"""
    )
    return conn


def invalidate(source: str | None = None) -> None:
    """Limpa o cache. source='alphavantage', 'sec', ou None (tudo)."""
    conn = _conn()
    try:
        if source in (None, "alphavantage"):
            conn.execute("DELETE FROM listing_status")
            conn.execute("DELETE FROM fetch_meta WHERE source = 'alphavantage'")
        if source in (None, "sec"):
            conn.execute("DELETE FROM cik_map")
            conn.execute("DELETE FROM filing_history")
            conn.execute("DELETE FROM submissions_cache")
            conn.execute("DELETE FROM fetch_meta WHERE source = 'sec'")
        conn.commit()
    finally:
        conn.close()


def _fresh(conn: sqlite3.Connection, source: str, ttl_days: int) -> bool:
    row = conn.execute(
        "SELECT fetched_at FROM fetch_meta WHERE source = ?", (source,)
    ).fetchone()
    if not row:
        return False
    return datetime.fromisoformat(row[0]) > datetime.now() - timedelta(days=ttl_days)


# ---------------------------------------------------------------------------
# Alpha Vantage LISTING_STATUS
# ---------------------------------------------------------------------------

def _parse_av_date(s: str) -> date | None:
    if not s or s.lower() == "null":
        return None
    return date.fromisoformat(s)


def refresh_listing_status(ttl_days: int = LISTING_STATUS_TTL_DAYS, force: bool = False) -> bool:
    """Busca o registro completo de ativos/deslistados da Alpha Vantage e
    cacheia. Devolve False sem chamar a rede se ALPHAVANTAGE_API_KEY nao
    estiver configurada, ou se o cache ja estiver fresco - nunca levanta
    excecao por falta de chave, so desiste silenciosamente (ver docstring
    do modulo: esta fonte e opcional).
    """
    api_key = os.environ.get(ALPHAVANTAGE_API_KEY_ENV)
    if not api_key:
        return False

    conn = _conn()
    try:
        if not force and _fresh(conn, "alphavantage", ttl_days):
            return True

        rows: list[tuple] = []
        for state in ("active", "delisted"):
            resp = requests.get(
                ALPHAVANTAGE_URL,
                params={"function": "LISTING_STATUS", "state": state, "apikey": api_key},
                timeout=30,
            )
            resp.raise_for_status()
            text = resp.text
            # A API devolve JSON de erro (chave invalida, limite excedido)
            # em vez de CSV quando algo da errado - nao confunda com dado.
            if not text.lstrip().startswith("symbol,"):
                return False
            lines = text.strip().splitlines()[1:]  # pula o header
            for line in lines:
                parts = line.split(",")
                if len(parts) < 7:
                    continue
                symbol, name, exchange, _asset_type, ipo, delist, status = parts[:7]
                rows.append((symbol, name, exchange, ipo, delist, status))

        if not rows:
            return False

        conn.execute("DELETE FROM listing_status")
        conn.executemany(
            "INSERT OR REPLACE INTO listing_status VALUES (?, ?, ?, ?, ?, ?)",
            rows,
        )
        conn.execute(
            "INSERT INTO fetch_meta(source, fetched_at) VALUES ('alphavantage', ?) "
            "ON CONFLICT(source) DO UPDATE SET fetched_at = excluded.fetched_at",
            (datetime.now().isoformat(),),
        )
        conn.commit()
        return True
    finally:
        conn.close()


def known_delisting(symbol: str) -> DelistingRecord | None:
    """Registro de deslistagem confirmado, se existir e a Alpha Vantage
    estiver configurada. None nao significa "nunca existiu" - so significa
    "esta fonte nao confirma nada" (ver limite de cobertura no docstring).
    """
    if not refresh_listing_status():
        return None
    conn = _conn()
    try:
        row = conn.execute(
            "SELECT symbol, name, exchange, ipo_date, delisting_date, status "
            "FROM listing_status WHERE symbol = ? AND status = 'Delisted'",
            (symbol.upper(),),
        ).fetchone()
    finally:
        conn.close()
    if not row:
        return None
    symbol, name, exchange, ipo, delist, status = row
    return DelistingRecord(
        symbol=symbol,
        name=name,
        exchange=exchange,
        ipo_date=_parse_av_date(ipo),
        delisting_date=_parse_av_date(delist),
        status=status,
    )


# ---------------------------------------------------------------------------
# SEC EDGAR - CIK atual por ticker
# ---------------------------------------------------------------------------

def _refresh_cik_map(ttl_days: int = SEC_TICKERS_TTL_DAYS, force: bool = False) -> bool:
    contact = os.environ.get(SEC_CONTACT_ENV)
    if not contact:
        return False

    conn = _conn()
    try:
        if not force and _fresh(conn, "sec", ttl_days):
            return True

        resp = sec_get(
            SEC_TICKERS_URL,
            headers={"User-Agent": f"h0-research personal non-commercial ({contact})"},
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()

        rows = [
            (entry["ticker"].upper(), int(entry["cik_str"]), entry["title"])
            for entry in data.values()
        ]
        conn.execute("DELETE FROM cik_map")
        conn.executemany(
            "INSERT OR REPLACE INTO cik_map VALUES (?, ?, ?)", rows
        )
        conn.execute(
            "INSERT INTO fetch_meta(source, fetched_at) VALUES ('sec', ?) "
            "ON CONFLICT(source) DO UPDATE SET fetched_at = excluded.fetched_at",
            (datetime.now().isoformat(),),
        )
        conn.commit()
        return True
    finally:
        conn.close()


@dataclass
class CikMatch:
    cik: int
    registrant_name: str


def resolve_cik(symbol: str) -> CikMatch | None:
    """CIK ATUAL do ticker (snapshot de hoje, nao historico - ver docstring
    do modulo). None se H0_SEC_CONTACT nao estiver configurada ou o ticker
    nao for encontrado no mapeamento da SEC.
    """
    if not _refresh_cik_map():
        return None
    conn = _conn()
    try:
        row = conn.execute(
            "SELECT cik, registrant_name FROM cik_map WHERE symbol = ?",
            (symbol.upper(),),
        ).fetchone()
    finally:
        conn.close()
    return CikMatch(cik=row[0], registrant_name=row[1]) if row else None


# ---------------------------------------------------------------------------
# SEC EDGAR - historico de filings (confirma existencia, nao morte)
# ---------------------------------------------------------------------------

SEC_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
FILING_HISTORY_TTL_DAYS = 14


@dataclass
class FilingRecord:
    cik: int
    first_filing_date: date
    last_filing_date: date

    def existed_on(self, target: date) -> bool:
        """True se ja havia pelo menos um filing ate `target`. So confirma
        que a empresa comecou a existir como registrante - nao diz nada
        sobre o que aconteceu depois de last_filing_date (ver docstring do
        modulo, item 3)."""
        return target >= self.first_filing_date


def filing_history(symbol: str) -> FilingRecord | None:
    """Historico de filings do registrante atual do ticker, via EDGAR
    submissions. None se H0_SEC_CONTACT nao configurada, o ticker nao
    resolver CIK, ou a busca falhar.

    NOTA: usa o CIK ATUAL de resolve_cik() (ver limite de "snapshot de
    hoje" no item 2 do docstring do modulo) - para um ticker reciclado,
    isto confirma a existencia do dono ATUAL, nao necessariamente da
    empresa que estava por tras do ticker na data do post.

    NOTA 2: `first_filing_date` usa o range completo (`filings.recent` +
    `filings.files[].filingFrom`, que o proprio EDGAR ja devolve sem
    precisar baixar os arquivos de arquivo mais antigos) - nao e limitado
    aos ~1000 filings mais recentes.
    """
    contact = os.environ.get(SEC_CONTACT_ENV)
    if not contact:
        return None
    match = resolve_cik(symbol)
    if not match:
        return None

    conn = _conn()
    try:
        row = conn.execute(
            "SELECT first_filing_date, last_filing_date, fetched_at "
            "FROM filing_history WHERE cik = ?",
            (match.cik,),
        ).fetchone()
        if row and datetime.fromisoformat(row[2]) > datetime.now() - timedelta(days=FILING_HISTORY_TTL_DAYS):
            return FilingRecord(match.cik, date.fromisoformat(row[0]), date.fromisoformat(row[1]))

        data = _fetch_submissions(match.cik, contact)
        if data is None:
            return None

        recent_dates = data.get("filings", {}).get("recent", {}).get("filingDate", [])
        if not recent_dates:
            return None
        candidates = list(recent_dates)
        for f in data.get("filings", {}).get("files", []):
            if f.get("filingFrom"):
                candidates.append(f["filingFrom"])

        first = min(date.fromisoformat(d) for d in candidates)
        last = max(date.fromisoformat(d) for d in recent_dates)

        conn.execute(
            "INSERT OR REPLACE INTO filing_history VALUES (?, ?, ?, ?)",
            (match.cik, first.isoformat(), last.isoformat(), datetime.now().isoformat()),
        )
        conn.commit()
        return FilingRecord(match.cik, first, last)
    finally:
        conn.close()


def _fetch_submissions(cik: int, contact: str, ttl_days: int = FILING_HISTORY_TTL_DAYS, force: bool = False) -> dict | None:
    """Busca (com cache) o payload bruto de submissions.json pra um CIK.
    Compartilhado entre filing_history() e h0/edgar.py's recent_filings() -
    evita duas buscas separadas pro mesmo CIK.
    """
    conn = _conn()
    try:
        row = conn.execute(
            "SELECT payload, fetched_at FROM submissions_cache WHERE cik = ?", (cik,)
        ).fetchone()
        if row and not force and datetime.fromisoformat(row[1]) > datetime.now() - timedelta(days=ttl_days):
            return json.loads(row[0])

        resp = sec_get(
            SEC_SUBMISSIONS_URL.format(cik=cik),
            headers={"User-Agent": f"h0-research personal non-commercial ({contact})"},
            timeout=30,
        )
        if resp.status_code != 200:
            return None
        data = resp.json()
        conn.execute(
            "INSERT OR REPLACE INTO submissions_cache VALUES (?, ?, ?)",
            (cik, json.dumps(data), datetime.now().isoformat()),
        )
        conn.commit()
        return data
    finally:
        conn.close()


@dataclass
class FilingMeta:
    cik: int
    form: str
    accession_number: str
    primary_document: str
    filing_date: date
    # instante de aceitacao - o campo certo pra data de evento (ver CLAUDE.md
    # secao 11, "armadilha critica"). None nos raros casos em que o EDGAR nao
    # devolve o campo.
    acceptance_datetime: datetime | None
    report_date: date | None  # fim do periodo fiscal - NAO USAR como data de evento


def recent_filings(symbol: str, form: str | None = None) -> list[FilingMeta]:
    """Filings recentes (ate ~1000 mais recentes, ver NOTA 2 de
    filing_history) do registrante atual do ticker, opcionalmente filtrados
    por tipo de formulario (ex.: form="10-K"). Lista vazia se H0_SEC_CONTACT
    nao configurada, CIK nao resolver, ou a busca falhar - nunca levanta
    excecao.
    """
    contact = os.environ.get(SEC_CONTACT_ENV)
    if not contact:
        return []
    match = resolve_cik(symbol)
    if not match:
        return []
    data = _fetch_submissions(match.cik, contact)
    if not data:
        return []

    recent = data.get("filings", {}).get("recent", {})
    forms = recent.get("form", [])
    out = []
    for i, f in enumerate(forms):
        if form and f != form:
            continue
        acc = recent.get("acceptanceDateTime", [None] * len(forms))[i]
        rpt = recent.get("reportDate", [None] * len(forms))[i]
        out.append(
            FilingMeta(
                cik=match.cik,
                form=f,
                accession_number=recent["accessionNumber"][i],
                primary_document=recent["primaryDocument"][i],
                filing_date=date.fromisoformat(recent["filingDate"][i]),
                acceptance_datetime=datetime.fromisoformat(acc) if acc else None,
                report_date=date.fromisoformat(rpt) if rpt else None,
            )
        )
    return out
