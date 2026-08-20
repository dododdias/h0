"""
Precos de fechamento ajustado e retorno forward para os sinais extraidos.

Dado (ticker, data_do_post), calcula o preco na data do post e nos horizontes
de +30/+90/+180 dias corridos, sempre ao lado do retorno do SPY no mesmo
periodo exato. Retorno absoluto sem benchmark nao diz nada (CLAUDE.md secao
7, etapa 3) - por isso nao existe uma funcao aqui que devolva so o retorno do
ticker sem o do SPY junto.

Decisoes documentadas, na ordem em que voce provavelmente vai precisar delas:

1. "Fechamento ajustado" = Close com auto_adjust=True do yfinance (splits e
   dividendos incorporados). ARMADILHA conhecida: esse numero e recalculado
   retroativamente toda vez que uma nova acao corporativa acontece - um split
   ou dividendo hoje reescreve o preco ajustado de anos atras. O cache tem
   TTL curto (7 dias, DEFAULT_TTL_DAYS) por causa disso; nao e garantia
   nenhuma, so reduz a chance de servir um preco desatualizado por muito
   tempo. Use invalidate(symbol) apos uma acao corporativa que voce sabe que
   aconteceu recentemente.

2. Dias nao uteis (fim de semana, feriado): PricePoint guarda
   date_requested E date_used separados. Se caiu num fim de semana, date_used
   e o proximo pregao com dado disponivel - nunca escondido, sempre no
   retorno.

3. Deslistagem/falencia: NUNCA vira NaN silenciosamente descartado. Se a
   entrada (data do post) resolve normalmente mas a saida (horizonte) nao
   tem preco algum dentro da janela de busca E o horizonte ja deveria ter
   acontecido, o status vira DELISTED e o retorno do ticker e forcado a
   -1.0 (-100%). Isso e uma aproximacao deliberadamente conservadora, nao um
   fato verificado por uma fonte de corporate actions: uma aquisicao paga em
   dinheiro tambem faria o ticker sumir e nao e perda total. A alternativa -
   descartar o sinal - e survivorship bias, que infla sistematicamente o
   resultado do backtest (ver CLAUDE.md etapa 3). Entre as duas
   aproximacoes erradas, essa e a que nao mente a favor da estrategia.

   LIMITACAO REAL, DESCOBERTA TESTANDO E NAO SO PRESUMIDA: o Yahoo Finance
   (fonte por baixo do yfinance) tende a PURGAR o historico inteiro de
   simbolos que faliram/deslistaram de vez, em vez de manter os dados ate a
   data da deslistagem e parar. Testado contra SIVB, FRC, NKLA, GOEV, RIDE,
   PRTY, JCP, SAVE, FFIE, LOTZ, BYON, TUP e WEWKQ: todos retornam zero linhas
   mesmo para janelas em que o papel definitivamente estava sendo negociado.
   Isso significa que, na pratica, uma falencia real tende a aparecer como
   NO_DATA (sem preco de entrada nenhum), nao como DELISTED - porque a
   funcao nunca consegue nem confirmar que o ticker existiu.

   MITIGACAO PARCIAL (`h0/registry.py`): quando a entrada vem NO_DATA do
   yfinance, cruzamos com o registro de deslistagens da Alpha Vantage. Se
   ele confirma que o ticker existiu e deslistou depois de post_date, a
   entrada e promovida para DELISTED (retorno forcado a -1.0 em todos os
   horizontes) em vez de sumir. Testado contra os mesmos 14 casos acima:
   **achou 3 (NKLA, GOEV, LOTZ), nao achou 11** - entre os que nao achou
   estao justamente SIVB, FRC e BBBY, os casos que motivaram essa mudanca.
   A hipotese e que falencias com halt administrativo (FDIC, cancelamento
   judicial em Capitulo 11) nao passam pelo processo padrao de "delisting
   notice" que alimenta esse dataset. **Isto e uma melhoria de cobertura
   parcial, nao uma correcao do problema** - yfinance + Alpha Vantage juntos
   ainda nao sao uma fonte livre de survivorship bias, e a etapa 4
   provavelmente vai precisar de outra fonte (um dump tipo CRSP, ou uma
   lista propria de deslistagens) para fechar os casos que sobram. Ver
   `h0/registry.py` para o detalhe e a lista completa testada.

4. Reuso de simbolo: `h0/registry.py` tambem expoe `resolve_cik()`, que da o
   CIK atual (identificador da SEC, permanente por entidade, nunca
   reciclado) de um ticker. Mas e um SNAPSHOT DE HOJE, nao historico: "BBBY"
   antes de maio/2023 e a Bed Bath & Beyond original (que faliu); "BBBY"
   depois disso e a Overstock.com renomeada, que comprou a marca na
   falencia. Mesmo simbolo, duas empresas diferentes, sem gap nos dados - e
   `resolve_cik("BBBY")` so devolve o CIK de quem detem o ticker agora, nao
   quem detinha na data de um post antigo. Isso NAO resolve reuso de ticker
   sozinho; serve como chave de identidade que `SignalPrices.cik` carrega
   para a etapa 4 comparar ao longo do tempo (se o CIK "atual" de um sinal
   antigo mudou desde entao, e um sinal de que o ticker foi reciclado).
   Resolver de verdade exige historico de CIK-por-data, fora do escopo desta
   etapa.

5. Horizonte que ainda nao aconteceu (post recente): status PENDING, retorno
   None. Nao e erro - o horizonte simplesmente nao existe ainda. Tambem cobre
   a janela cinzenta logo antes de "hoje", onde a ausencia de dado pode ser
   so o pregao mais recente ainda nao publicado, nao uma deslistagem.

6. Cache em sqlite (`h0/data/prices_cache.sqlite`, fora do git). Guarda closes
   por (symbol, date) e metadado de quando cada simbolo foi buscado por
   ultimo. invalidate(symbol=None) limpa tudo ou um simbolo so. Separado do
   cache de `h0/registry.py` (`registry_cache.sqlite`) - fontes de dado
   diferentes, TTLs diferentes, nao faz sentido compartilhar arquivo.
"""

import os
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import Enum

import pandas as pd
import yfinance as yf

from h0 import registry

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
DB_PATH = os.path.join(DATA_DIR, "prices_cache.sqlite")

SPY = "SPY"
HORIZONS_DAYS = (30, 90, 180)

# Preco ajustado pode ser reescrito retroativamente por splits/dividendos
# novos (ver item 1 do docstring do modulo) - por isso o cache nao e eterno.
DEFAULT_TTL_DAYS = 7

# Janela de busca a partir de uma data-alvo para achar o proximo pregao.
# 10 dias cobre qualquer sequencia de feriados+fim de semana do mercado
# americano com folga; nao existe feriado de mercado com mais de ~4 dias
# seguidos fechado.
LOOKAHEAD_DAYS = 10


class Status(str, Enum):
    OK = "ok"
    PENDING = "pending"    # horizonte ainda nao chegou (ou esta na zona cinzenta perto de hoje)
    DELISTED = "delisted"  # falencia/deslistagem CONFIRMADA (yfinance apos entrada real, ou Alpha Vantage) - retorno forcado a -1.0
    # empresa real confirmada (EDGAR tem filing antes de post_date), mas sem
    # preco recuperavel e sem confirmacao de que ela morreu depois - destino
    # desconhecido de proposito. Nao forcamos retorno aqui: entra no calculo
    # de limites (bounds) da etapa 4 - ver CLAUDE.md - com o significado de
    # "sinal censurado", nao "sinal com resultado conhecido".
    UNRECOVERABLE = "unrecoverable"
    NO_DATA = "no_data"    # nenhuma fonte confirma que o ticker existiu - provavel erro de extracao, descarta sempre


@dataclass
class PricePoint:
    date_requested: date
    date_used: date | None  # None quando status != OK
    close: float | None
    status: Status


@dataclass
class ForwardReturn:
    horizon_days: int
    exit: PricePoint
    ticker_return: float | None   # None = pending ou no_data; -1.0 forcado se delisted
    spy_return: float | None
    excess_return: float | None   # ticker_return - spy_return


@dataclass
class SignalPrices:
    symbol: str
    post_date: date
    entry: PricePoint
    horizons: dict[int, ForwardReturn]  # vazio se entry.status not in (OK, DELISTED)
    # CIK atual (snapshot de hoje, nao historico - ver item 4 do docstring
    # do modulo). None se H0_SEC_CONTACT nao estiver configurada ou o
    # ticker nao for encontrado.
    cik: int | None = None
    registrant_name: str | None = None


# ---------------------------------------------------------------------------
# Cache (sqlite)
# ---------------------------------------------------------------------------

def _conn() -> sqlite3.Connection:
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """CREATE TABLE IF NOT EXISTS bars (
            symbol TEXT NOT NULL,
            date TEXT NOT NULL,
            close REAL NOT NULL,
            PRIMARY KEY (symbol, date)
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS fetch_meta (
            symbol TEXT PRIMARY KEY,
            range_start TEXT NOT NULL,
            range_end TEXT NOT NULL,
            fetched_at TEXT NOT NULL,
            had_data INTEGER NOT NULL
        )"""
    )
    return conn


def invalidate(symbol: str | None = None) -> None:
    """Limpa o cache. symbol=None limpa tudo; um simbolo limpa so aquele.

    Chame depois de uma acao corporativa recente conhecida (split, dividendo
    grande) - o TTL de 7 dias e uma rede de seguranca, nao substitui isso.
    """
    conn = _conn()
    try:
        if symbol:
            sym = symbol.upper()
            conn.execute("DELETE FROM bars WHERE symbol = ?", (sym,))
            conn.execute("DELETE FROM fetch_meta WHERE symbol = ?", (sym,))
        else:
            conn.execute("DELETE FROM bars")
            conn.execute("DELETE FROM fetch_meta")
        conn.commit()
    finally:
        conn.close()


def _cache_covers(conn: sqlite3.Connection, symbol: str, start: date, end: date, ttl_days: int) -> bool:
    row = conn.execute(
        "SELECT range_start, range_end, fetched_at FROM fetch_meta WHERE symbol = ?",
        (symbol,),
    ).fetchone()
    if not row:
        return False
    range_start, range_end, fetched_at = row
    fresh = datetime.fromisoformat(fetched_at) > datetime.now() - timedelta(days=ttl_days)
    covers = range_start <= start.isoformat() and range_end >= end.isoformat()
    return fresh and covers


def _download(symbol: str, start: date, end: date) -> pd.DataFrame:
    """Baixa Close ajustado (splits + dividendos) do yfinance.

    `end` e exclusivo na API do yfinance, por isso soma 1 dia para incluir
    a propria data `end` no resultado.
    """
    df = yf.download(
        symbol,
        start=start.isoformat(),
        end=(end + timedelta(days=1)).isoformat(),
        auto_adjust=True,
        progress=False,
        threads=False,
    )
    if isinstance(df.columns, pd.MultiIndex):
        # yf.download sempre devolve colunas MultiIndex (Close, SYMBOL),
        # mesmo para um simbolo so.
        df.columns = df.columns.get_level_values(0)
    return df


def _ensure_cached(symbol: str, start: date, end: date, ttl_days: int) -> None:
    conn = _conn()
    try:
        if _cache_covers(conn, symbol, start, end, ttl_days):
            return
        # Se ja existe uma faixa cacheada (mesmo desatualizada ou parcial),
        # busca a UNIAO dela com o pedido atual, nao so o delta. Guardar
        # so o delta deixaria um buraco nao-buscado no meio de
        # [range_start, range_end] que uma checagem futura de cobertura
        # confiaria erroneamente - _cache_covers so olha as pontas.
        row = conn.execute(
            "SELECT range_start, range_end FROM fetch_meta WHERE symbol = ?",
            (symbol,),
        ).fetchone()
        if row:
            start = min(start, date.fromisoformat(row[0]))
            end = max(end, date.fromisoformat(row[1]))

        df = _download(symbol, start, end)
        now = datetime.now().isoformat()
        had_data = 0 if df.empty else 1
        if not df.empty:
            rows = [
                (symbol, idx.date().isoformat(), float(close))
                for idx, close in df["Close"].items()
                if pd.notna(close)
            ]
            conn.executemany(
                "INSERT OR REPLACE INTO bars(symbol, date, close) VALUES (?, ?, ?)",
                rows,
            )
        conn.execute(
            """INSERT INTO fetch_meta(symbol, range_start, range_end, fetched_at, had_data)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(symbol) DO UPDATE SET
                 range_start = excluded.range_start,
                 range_end   = excluded.range_end,
                 fetched_at  = excluded.fetched_at,
                 had_data    = excluded.had_data""",
            (symbol, start.isoformat(), end.isoformat(), now, had_data),
        )
        conn.commit()
    finally:
        conn.close()


def _series(symbol: str, start: date, end: date, ttl_days: int) -> pd.Series:
    """Serie de closes cacheada (index=date, valor=close), buscando se preciso."""
    symbol = symbol.upper()
    _ensure_cached(symbol, start, end, ttl_days)
    conn = _conn()
    try:
        rows = conn.execute(
            "SELECT date, close FROM bars WHERE symbol = ? AND date >= ? AND date <= ? ORDER BY date",
            (symbol, start.isoformat(), end.isoformat()),
        ).fetchall()
    finally:
        conn.close()
    idx = [date.fromisoformat(r[0]) for r in rows]
    vals = [r[1] for r in rows]
    return pd.Series(vals, index=idx, dtype=float)


# ---------------------------------------------------------------------------
# Resolucao de pontos de preco
# ---------------------------------------------------------------------------

def _resolve_point(series: pd.Series, target: date, today: date) -> PricePoint:
    """Acha o preco no primeiro pregao >= target, dentro de LOOKAHEAD_DAYS.

    Se nao achar: PENDING quando a janela de busca ainda nao fechou (alvo no
    futuro, ou perto o suficiente de hoje que o dado mais recente pode so
    ainda nao ter sido publicado); NO_DATA quando a janela inteira ja ficou
    no passado sem produzir nenhum preco.
    """
    window_end = target + timedelta(days=LOOKAHEAD_DAYS)
    candidates = series[(series.index >= target) & (series.index <= window_end)]
    if not candidates.empty:
        d = candidates.index[0]
        return PricePoint(target, d, float(candidates.iloc[0]), Status.OK)
    if window_end >= today:
        return PricePoint(target, None, None, Status.PENDING)
    return PricePoint(target, None, None, Status.NO_DATA)


# ---------------------------------------------------------------------------
# API principal
# ---------------------------------------------------------------------------

def get_signal_prices(
    symbol: str,
    post_date: date,
    horizons: tuple[int, ...] = HORIZONS_DAYS,
    ttl_days: int = DEFAULT_TTL_DAYS,
) -> SignalPrices:
    """Preco de entrada + retorno forward em cada horizonte, contra o SPY.

    Se a entrada nao resolver (NO_DATA), `horizons` volta vazio - sem preco
    de entrada nao ha retorno para calcular, entao nao ha o que forcar.
    """
    symbol = symbol.upper()
    today = date.today()
    max_horizon = max(horizons)
    fetch_end = max(post_date + timedelta(days=max_horizon + LOOKAHEAD_DAYS), today)

    sym_series = _series(symbol, post_date, fetch_end, ttl_days)
    spy_series = _series(SPY, post_date, fetch_end, ttl_days)

    cik_match = registry.resolve_cik(symbol)
    cik = cik_match.cik if cik_match else None
    registrant_name = cik_match.registrant_name if cik_match else None

    entry = _resolve_point(sym_series, post_date, today)
    if entry.status == Status.NO_DATA:
        # yfinance nao tem preco nenhum. Antes de desistir, tenta duas
        # confirmacoes de existencia, nessa ordem (a primeira que bater
        # decide):
        #
        # 1. Alpha Vantage confirma DESLISTAGEM -> sabemos que morreu depois
        #    de post_date. Promove pra DELISTED, retorno forcado a -1.0.
        # 2. EDGAR confirma so EXISTENCIA (tinha filing antes de post_date)
        #    -> empresa real, mas nao sabemos se/quando morreu. Promove pra
        #    UNRECOVERABLE, sem forcar retorno - fica pra etapa 4 decidir
        #    nos dois limites (ver CLAUDE.md).
        #
        # Cobertura parcial nos dois casos, documentada em registry.py -
        # NO_DATA continua sendo o resultado mais comum pra falencia real.
        rec = registry.known_delisting(symbol)
        if rec and rec.existed_on(post_date):
            entry = PricePoint(post_date, None, None, Status.DELISTED)
        else:
            filing = registry.filing_history(symbol)
            if filing and filing.existed_on(post_date):
                entry = PricePoint(post_date, None, None, Status.UNRECOVERABLE)

    if entry.status not in (Status.OK, Status.DELISTED, Status.UNRECOVERABLE):
        return SignalPrices(symbol, post_date, entry, {}, cik, registrant_name)

    spy_entry = _resolve_point(spy_series, post_date, today)

    horizons_out: dict[int, ForwardReturn] = {}
    for h in horizons:
        target = post_date + timedelta(days=h)
        spy_exit = _resolve_point(spy_series, target, today)

        if entry.status == Status.DELISTED:
            # Sem preco de entrada confirmado (so a existencia, via
            # registry) - nao ha base pra calcular retorno percentual, entao
            # forca perda total em vez de descartar o sinal. Mesma logica
            # conservadora do caso "entrada OK, saida sumiu" abaixo.
            exit_pt = PricePoint(target, None, None, Status.DELISTED)
            ticker_return = -1.0
        elif entry.status == Status.UNRECOVERABLE:
            # EDGAR confirma que a empresa existia, mas nao confirma morte -
            # nao ha preco E nao ha confirmacao de deslistagem, entao NAO
            # forcamos retorno. Fica None de proposito; a etapa 4 decide
            # como tratar isto no limite pessimista (ver Status.UNRECOVERABLE
            # e CLAUDE.md).
            exit_pt = PricePoint(target, None, None, Status.UNRECOVERABLE)
            ticker_return = None
        else:
            exit_pt = _resolve_point(sym_series, target, today)
            if exit_pt.status == Status.NO_DATA:
                # Entrada existia, saida nao, horizonte ja passou -> tratado
                # como deslistagem/falencia. Aproximacao conservadora, ver
                # item 3 do docstring do modulo.
                exit_pt = PricePoint(exit_pt.date_requested, None, None, Status.DELISTED)
                ticker_return = -1.0
            elif exit_pt.status == Status.PENDING:
                ticker_return = None
            else:
                ticker_return = (exit_pt.close - entry.close) / entry.close

        if spy_entry.status == Status.OK and spy_exit.status == Status.OK:
            spy_return = (spy_exit.close - spy_entry.close) / spy_entry.close
        else:
            # SPY nao deveria faltar dado, mas nao presumimos - se faltar,
            # nao inventamos benchmark.
            spy_return = None

        excess_return = (
            round(ticker_return - spy_return, 4)
            if ticker_return is not None and spy_return is not None
            else None
        )

        horizons_out[h] = ForwardReturn(
            horizon_days=h,
            exit=exit_pt,
            ticker_return=None if ticker_return is None else round(ticker_return, 4),
            spy_return=None if spy_return is None else round(spy_return, 4),
            excess_return=excess_return,
        )

    return SignalPrices(symbol, post_date, entry, horizons_out, cik, registrant_name)
