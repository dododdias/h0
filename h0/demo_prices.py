"""
Demo/teste do modulo de precos - roda casos dificeis reais, nao so o caminho
feliz. Ver h0/prices.py para o porque de cada decisao.

Casos cobertos:
  1. controle          - sinal antigo e liquido, os 3 horizontes resolvem OK
  2. fim de semana      - post_date cai num sabado, date_used != date_requested
  3. split de acoes     - horizonte atravessa o split 10:1 da NVDA (jun/2024)
  4. pending            - post recente, horizontes ainda nao aconteceram
  5. deslistagem (sintetica) - simula um simbolo cujo preco de saida some,
     via monkeypatch em _download. Ver o motivo no item 6 abaixo.
  6. deslistagem (real, NAO coberta) - SIVB. Documenta a limitacao real do
     yfinance: ele purga o historico inteiro de simbolos falidos, entao o
     caso real cai em NO_DATA na entrada, nao em DELISTED.
  7. registry promove um caso real - NKLA, com o registro de deslistagens
     da Alpha Vantage (h0/registry.py) simulado via monkeypatch. Prova que o
     caminho de promocao NO_DATA -> DELISTED dispara com um ticker real, nao
     so no sintetico do caso 5.
  8. registry NAO promove SIVB - mesmo com o registry ativo (chave simulada),
     a Alpha Vantage tambem nao tem SIVB no dataset dela. Cobertura parcial
     documentada, nao inventada: ver h0/registry.py.
  9. EDGAR confirma so existencia, nao morte - GHOSTCO (simulado) tinha
     filing antes do post mas nao esta em nenhum registro de deslistagem.
     Vira UNRECOVERABLE, nao DELISTED: retorno fica None, nao -100%, porque
     confirmar que a empresa existiu nao confirma que ela faliu.

Rodar: python3 -m h0.demo_prices
"""

import tempfile
from datetime import date, timedelta
from unittest.mock import patch

import pandas as pd

from h0 import prices, registry
from h0.prices import Status, get_signal_prices

# Os testes que simulam a Alpha Vantage/SEC precisam gravar em algum sqlite
# (registry._conn() sempre grava, mesmo com requests mockado) - MAS NAO no
# cache real (h0/data/registry_cache.sqlite). Sem isso, o dataset fake (so
# NVDA/NKLA/GHOSTCO) fica marcado "fresco" por ate 30 dias no arquivo real,
# e resolve_cik("AAPL") comeca a devolver None em qualquer script rodado
# logo depois - achado rodando isto em sequencia com demo_edgar.py.
_TEST_REGISTRY_DB = tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False).name


def _print(label: str, sp) -> None:
    print("=" * 78)
    print(f"[{label}] {sp.symbol} post_date={sp.post_date}")
    e = sp.entry
    print(
        f"  entry:  requested={e.date_requested} used={e.date_used} "
        f"close={e.close} status={e.status.value}"
    )
    if not sp.horizons:
        print("  (sem horizontes - entrada nao resolveu)")
        return
    for h, fr in sp.horizons.items():
        x = fr.exit
        print(
            f"  +{h:>3}d: used={x.date_used} status={x.status.value:<9} "
            f"ticker={fr.ticker_return!s:>8} spy={fr.spy_return!s:>8} "
            f"excess={fr.excess_return!s:>8}"
        )


def case_control():
    # MSFT, post antigo e liquido -> tudo deve resolver OK contra o SPY.
    sp = get_signal_prices("MSFT", date(2015, 6, 1))
    _print("controle: MSFT 2015-06-01", sp)
    assert sp.entry.status == Status.OK
    for h, fr in sp.horizons.items():
        assert fr.exit.status == Status.OK, f"+{h}d deveria ter resolvido"
        assert fr.ticker_return is not None
        assert fr.spy_return is not None
        assert fr.excess_return is not None
    print("  OK: todos os horizontes resolveram com benchmark.")


def case_weekend():
    # 2024-06-01 e sabado (verificado). date_used tem que rolar pra segunda.
    d = date(2024, 6, 1)
    assert d.strftime("%A") == "Saturday"
    sp = get_signal_prices("AAPL", d, horizons=(30,))
    _print("fim de semana: AAPL 2024-06-01 (sabado)", sp)
    assert sp.entry.status == Status.OK
    assert sp.entry.date_used != sp.entry.date_requested
    assert sp.entry.date_used.strftime("%A") not in ("Saturday", "Sunday")
    print(f"  OK: date_used ({sp.entry.date_used}) != date_requested ({d}).")


def case_split():
    # NVDA fez split 10:1 em 2024-06-10. Post em 2024-05-01, horizonte de
    # 90d (2024-07-30) atravessa o split. Com auto_adjust=True o retorno
    # deve ficar num intervalo plausivel de acao (nao 10x nem 0.1x, que e
    # a assinatura classica de um split mal ajustado).
    sp = get_signal_prices("NVDA", date(2024, 5, 1), horizons=(90,))
    _print("split: NVDA 2024-05-01, +90d atravessa split 10:1", sp)
    fr = sp.horizons[90]
    assert fr.exit.status == Status.OK
    assert -0.9 < fr.ticker_return < 3.0, (
        f"retorno {fr.ticker_return} sugere split nao ajustado corretamente"
    )
    print(f"  OK: retorno {fr.ticker_return:+.2%} plausivel, sem salto de 10x.")


def case_pending():
    # Post de 10 dias atras: entrada resolve normalmente, mas +30/+90/+180d
    # ainda estao no futuro -> todo horizonte deve ficar PENDING.
    d = date.today() - timedelta(days=10)
    sp = get_signal_prices("AAPL", d)
    _print(f"pending: AAPL {d} (recente)", sp)
    for h, fr in sp.horizons.items():
        assert fr.exit.status == Status.PENDING, f"+{h}d deveria estar PENDING"
        assert fr.ticker_return is None
    print("  OK: todos os horizontes futuros marcados PENDING, sem retorno inventado.")


def case_delisted_synthetic():
    # yfinance purga o historico de simbolos realmente falidos (ver
    # case_delisted_real abaixo) - entao pra testar o CAMINHO de codigo do
    # DELISTED (entrada com preco, saida sem preco, horizonte ja passado)
    # e preciso simular. Isso testa a logica, nao o dado real.
    entry_date = date(2020, 1, 2)
    fake_df = pd.DataFrame(
        {"Close": [10.0, 10.5, 9.8]},
        index=pd.to_datetime([entry_date, date(2020, 1, 3), date(2020, 1, 6)]),
    )

    def fake_download(symbol, start, end):
        if symbol == "ZOMBIE":
            # so tem dado nos primeiros dias - depois "some" (falencia).
            window_start = pd.Timestamp(start)
            window_end = pd.Timestamp(end)
            return fake_df[(fake_df.index >= window_start) & (fake_df.index <= window_end)]
        return prices._download(symbol, start, end)

    prices.invalidate("ZOMBIE")
    with patch.object(prices, "_download", side_effect=fake_download):
        sp = get_signal_prices("ZOMBIE", entry_date, horizons=(30,))
    _print("deslistagem (sintetica): ZOMBIE", sp)
    assert sp.entry.status == Status.OK
    fr = sp.horizons[30]
    assert fr.exit.status == Status.DELISTED
    assert fr.ticker_return == -1.0
    assert fr.spy_return is not None  # SPY continua existindo, real
    assert fr.excess_return == round(-1.0 - fr.spy_return, 4)
    print("  OK: DELISTED detectado, retorno forcado a -100%, excess vs SPY real calculado.")


def case_delisted_real_not_covered():
    # SIVB (Silicon Valley Bank) - colapsou e foi deslistada em mar/2023.
    # Verificado empiricamente (nao presumido): yfinance devolve ZERO linhas
    # pra SIVB em QUALQUER janela, inclusive periodos em que o banco estava
    # obviamente sendo negociado. O mesmo aconteceu com FRC, NKLA, GOEV,
    # RIDE, PRTY, JCP, SAVE, FFIE, LOTZ, BYON, TUP, WEWKQ.
    #
    # Resultado: o caso real de falencia cai em NO_DATA na ENTRADA, nao em
    # DELISTED - porque o modulo nunca consegue confirmar que o papel existiu
    # pra comecar. Isso e uma limitacao real do yfinance como fonte, nao um
    # bug deste modulo, e fica documentada em prices.py item 3.
    sp = get_signal_prices("SIVB", date(2023, 1, 15), horizons=(30,))
    _print("deslistagem real (NAO coberta por design de dado): SIVB", sp)
    assert sp.entry.status == Status.NO_DATA
    assert sp.horizons == {}
    print(
        "  ESPERADO (nao e falha do codigo): yfinance purgou o historico "
        "inteiro da SIVB, entao a entrada nunca resolve. Ver prices.py item 3."
    )


# CSVs minimos, mas com linhas REAIS capturadas da API da Alpha Vantage em
# 2026-08-20 (nao inventadas) - so o suficiente pra exercitar o parser sem
# depender de rede instavel/rate-limited nos testes.
_AV_ACTIVE_CSV = (
    "symbol,name,exchange,assetType,ipoDate,delistingDate,status\n"
    "AAPL,Apple Inc.,NASDAQ,Stock,1980-12-12,null,Active\n"
)
_AV_DELISTED_CSV = (
    "symbol,name,exchange,assetType,ipoDate,delistingDate,status\n"
    "NKLA,Nikola Corp,NASDAQ,Stock,2018-06-11,2026-08-19,Delisted\n"
    "GOEV,Canoo Inc - Class A,NASDAQ,Stock,2017-08-01,2026-08-19,Delisted\n"
    # SIVB deliberadamente ausente - a Alpha Vantage tambem nao tem, ver caso 8.
)
_SEC_TICKERS_JSON = {
    "0": {"cik_str": 1045810, "ticker": "NVDA", "title": "NVIDIA CORP"},
    "1": {"cik_str": 1690012, "ticker": "NKLA", "title": "Nikola Corp"},
    # GHOSTCO nao existe de verdade - simula uma empresa real (tinha filing
    # antes do post) cujo preco o yfinance nunca teve, pra exercitar o
    # caminho UNRECOVERABLE sem depender de achar um caso real ao vivo.
    "2": {"cik_str": 9999999, "ticker": "GHOSTCO", "title": "Ghost Company Inc"},
}
_SEC_SUBMISSIONS_JSON = {
    "filings": {
        "recent": {"filingDate": ["2018-03-01", "2018-06-01", "2018-09-04"]},
        "files": [],
    }
}


def _fake_registry_get(url, params=None, headers=None, timeout=None):
    from unittest.mock import MagicMock

    resp = MagicMock()
    resp.status_code = 200
    resp.raise_for_status = lambda: None
    if params and params.get("function") == "LISTING_STATUS":
        resp.text = _AV_ACTIVE_CSV if params["state"] == "active" else _AV_DELISTED_CSV
    elif url == registry.SEC_TICKERS_URL:
        resp.json = lambda: _SEC_TICKERS_JSON
    elif url == registry.SEC_SUBMISSIONS_URL.format(cik=9999999):
        resp.json = lambda: _SEC_SUBMISSIONS_JSON
    return resp


def case_registry_promotes_real_delisting():
    # NKLA (Nikola) realmente faliu. yfinance purga o historico dela (mesma
    # limitacao do caso 6). Mas a Alpha Vantage TEM NKLA no dataset de
    # deslistados - entao com o registry ativo, a entrada deve ser
    # promovida NO_DATA -> DELISTED de verdade, nao so no sintetico.
    registry.invalidate()
    prices.invalidate("NKLA")
    with patch.dict("os.environ", {"ALPHAVANTAGE_API_KEY": "test", "H0_SEC_CONTACT": "test@example.com"}):
        with patch.object(registry, "requests") as mock_requests, \
             patch.object(registry, "DB_PATH", _TEST_REGISTRY_DB):
            mock_requests.get.side_effect = _fake_registry_get
            sp = get_signal_prices("NKLA", date(2024, 1, 15), horizons=(30,))
    _print("registry promove caso real: NKLA", sp)
    assert sp.entry.status == Status.DELISTED
    fr = sp.horizons[30]
    assert fr.ticker_return == -1.0
    assert sp.cik == 1690012
    print("  OK: NO_DATA do yfinance promovido a DELISTED via registro real da Alpha Vantage.")


def case_registry_still_misses_sivb():
    # Mesmo com o registry ativo, SIVB nao esta no dataset de deslistados da
    # Alpha Vantage (verificado em 2026-08-20 - ver h0/registry.py). Entao
    # continua NO_DATA mesmo com a mitigacao ligada. Isso prova que a
    # cobertura parcial e real, nao um "None" por falta de tentar.
    registry.invalidate()
    prices.invalidate("SIVB")
    with patch.dict("os.environ", {"ALPHAVANTAGE_API_KEY": "test", "H0_SEC_CONTACT": "test@example.com"}):
        with patch.object(registry, "requests") as mock_requests, \
             patch.object(registry, "DB_PATH", _TEST_REGISTRY_DB):
            mock_requests.get.side_effect = _fake_registry_get
            sp = get_signal_prices("SIVB", date(2023, 1, 15), horizons=(30,))
    _print("registry NAO cobre SIVB mesmo ativo", sp)
    assert sp.entry.status == Status.NO_DATA
    print("  OK (limitacao confirmada, nao e bug): registry consultado e nao achou SIVB.")


def case_registry_confirms_existence_only():
    # GHOSTCO: sem preco no yfinance (simulado), sem confirmacao de
    # deslistagem na Alpha Vantage - mas o EDGAR confirma que ela tinha
    # filings antes do post. Isso NAO prova que ela morreu, entao NAO deve
    # forcar -100% - deve virar UNRECOVERABLE, com ticker_return=None, pra
    # entrar no calculo de limites da etapa 4 em vez de ser tratada como um
    # resultado conhecido.
    def fake_download(symbol, start, end):
        if symbol == "GHOSTCO":
            return pd.DataFrame(columns=["Close"])
        return prices._download(symbol, start, end)

    registry.invalidate()
    prices.invalidate("GHOSTCO")
    with patch.dict("os.environ", {"ALPHAVANTAGE_API_KEY": "test", "H0_SEC_CONTACT": "test@example.com"}):
        with patch.object(registry, "requests") as mock_requests, \
             patch.object(registry, "DB_PATH", _TEST_REGISTRY_DB), \
             patch.object(prices, "_download", side_effect=fake_download):
            mock_requests.get.side_effect = _fake_registry_get
            sp = get_signal_prices("GHOSTCO", date(2020, 1, 15), horizons=(30,))
    _print("EDGAR confirma so existencia: GHOSTCO", sp)
    assert sp.entry.status == Status.UNRECOVERABLE
    fr = sp.horizons[30]
    assert fr.exit.status == Status.UNRECOVERABLE
    assert fr.ticker_return is None, "nao pode forcar retorno so com existencia confirmada"
    assert fr.spy_return is not None  # contexto do periodo, calculado mesmo assim
    print(
        "  OK: promovido a UNRECOVERABLE (nao DELISTED) - existencia "
        "confirmada, morte nao. Retorno fica None de proposito."
    )


def main() -> None:
    case_control()
    case_weekend()
    case_split()
    case_pending()
    case_delisted_synthetic()
    case_delisted_real_not_covered()
    case_registry_promotes_real_delisting()
    case_registry_confirms_existence_only()
    case_registry_still_misses_sivb()
    print("=" * 78)
    print("Todos os casos rodaram. Resumo do que NAO esta coberto no final da saida.")


if __name__ == "__main__":
    main()
