"""
Demo/teste da ingestao via EDGAR - etapa 2' (CLAUDE.md secao 11).

Ao contrario de demo.py e demo_prices.py, os casos 1 e 2 aqui batem em rede
de verdade (SEC EDGAR, sem chave, mas com throttle real de 0.12s/req) -
rodar isto processa ~15-20 requisicoes e demora uns segundos. Precisa de
H0_SEC_CONTACT configurada (ver registry.py); sem isso os casos 1-2 sao
pulados, nao falham.

Casos cobertos:
  1. taxa de extracao do Item 7 medida contra 10 filings REAIS - nao
     presumida. Rodada 1 (heuristico "titulo tem que estar na mesma linha
     do cabecalho"): 5/10. Depois de corrigir pra aceitar titulo na
     proxima linha e usar "o que vem depois" como sinal de indice-vs-real
     (ver edgar.py): **9/10** (2026-08-20). Unica falha: JPM, estrutural
     (MD&A incorporada por referencia, convencao do setor financeiro).
  2. armadilha do look-ahead bias, com um filing real: o 10-K da Apple pro
     ano fiscal 2023 tem report_date=2023-09-30 mas so foi aceito em
     2023-11-02 - mais de um mes de diferenca.
  3. carregador do lexico LM contra um CSV sintetico (nao o arquivo real -
     ver licenca em lexicon_lm.py) e score_filing() ponta a ponta.
  4. build_universe() - Finance excluido por padrao (motivo medido, ver
     edgar.py), e o aviso de que nao e composicao historica do S&P 500.
  5. is_probable_foreign_filer() contra um caso real (TSM, que reporta
     20-F/6-K, nunca 10-K) - elegibilidade, nao falha de extracao.

A tabela completa por setor (64 empresas, 11 setores) que fundamenta a
exclusao de Finance e o piso de 85% esta em CLAUDE.md secao 11 - grande
demais (e demorada demais, ~50s de rede) pra rodar em todo `demo_edgar.py`;
fica documentada, nao re-executada a cada chamada.

Rodar: python3 -m h0.demo_edgar
"""

import os
import tempfile

from h0 import edgar, registry
from h0.lexicon_lm import LMLexicon, load_lm_dictionary
from h0.score import score_filing

SAMPLE_10K = ["AAPL", "MSFT", "KO", "JPM", "WMT", "GOOGL", "AMZN", "JNJ", "PG", "HD"]


def case_extraction_rate():
    if not os.environ.get(registry.SEC_CONTACT_ENV):
        print("=" * 78)
        print("[taxa de extracao] PULADO - H0_SEC_CONTACT nao configurada")
        return

    print("=" * 78)
    print(f"[taxa de extracao] Item 7 em {len(SAMPLE_10K)} 10-Ks reais")
    ok = 0
    for sym in SAMPLE_10K:
        filings = edgar.list_10k_filings(sym)
        if not filings:
            print(f"  {sym:6} SEM FILINGS (ver is_probable_foreign_filer - caso real: TSM)")
            continue
        f = filings[-1]
        html = edgar.fetch_document(f)
        if html is None:
            print(f"  {sym:6} FALHA AO BAIXAR")
            continue
        r = edgar.extract_item7(html)
        status = "OK" if r.ok else f"FALHA({r.reason})"
        print(f"  {sym:6} {f.filing_date}  words={r.word_count:>5}  {status}")
        if r.ok:
            ok += 1
            if sym in ("AAPL", "JNJ"):  # amostra pra revisao manual, nao todas
                print(f"         inicio: {r.text[:160]!r}")

    rate = ok / len(SAMPLE_10K)
    print(f"\n  TAXA MEDIDA: {ok}/{len(SAMPLE_10K)} = {rate:.0%}")
    print(
        "  Isto e a metrica de qualidade que CLAUDE.md secao 11 pede pra "
        "reportar - nao presuma que melhorou sem rodar de novo."
    )
    # JPM (bancos, estrutural) e a unica falha esperada nesta amostra -
    # piso de 80% deixa margem sem mascarar uma regressao de verdade.
    assert rate >= 0.8, f"taxa caiu abaixo do piso medido pos-fix (80%): {rate:.0%}"


def case_lookahead_trap():
    if not os.environ.get(registry.SEC_CONTACT_ENV):
        print("=" * 78)
        print("[look-ahead bias] PULADO - H0_SEC_CONTACT nao configurada")
        return

    print("=" * 78)
    print("[look-ahead bias] 10-K da Apple, ano fiscal 2023")
    filings = edgar.list_10k_filings("AAPL")
    fy2023 = next(f for f in filings if f.report_date and f.report_date.year == 2023)
    gap_days = (fy2023.acceptance_datetime.date() - fy2023.report_date).days
    print(f"  report_date (fim do periodo fiscal): {fy2023.report_date}")
    print(f"  acceptance_datetime (data de evento correta): {fy2023.acceptance_datetime}")
    print(f"  diferenca: {gap_days} dias")
    assert gap_days > 20, "esperava um gap real de varias semanas entre periodo e aceitacao"
    print(
        "  OK: usar report_date como data de entrada teria negociado com "
        f"{gap_days} dias de informacao que ainda nao era publica."
    )


# CSV sintetico minimo, so pra exercitar o loader - NAO e o dicionario real
# (ver licenca em lexicon_lm.py). Formato: mesmas colunas do arquivo oficial.
_FAKE_LM_CSV = """Word,Negative,Positive,Uncertainty,Weak_Modal,Strong_Modal
APPROXIMATELY,0,0,2009,0,0
MAY,0,0,0,2009,0
COULD,0,0,0,2009,0
UNCERTAIN,0,0,2009,0,0
BELIEVE,0,0,0,0,0
STRONG,0,2009,0,0,0
"""


def case_lm_lexicon_and_score():
    print("=" * 78)
    print("[lexico LM sintetico + score_filing]")
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as fh:
        fh.write(_FAKE_LM_CSV)
        path = fh.name
    try:
        lex = load_lm_dictionary(path)
        assert "uncertain" in lex.uncertainty
        assert "may" in lex.weak_modal
        assert "could" in lex.weak_modal
        assert lex.vagueness == {"uncertain", "approximately", "may", "could"}
        print(f"  loader OK: vagueness={sorted(lex.vagueness)}")

        specific = "Revenue increased 12% to $4.2 billion in fiscal 2023, driven by a 340 basis point margin expansion."
        vague = "Results may vary and could be uncertain due to approximately several factors that may affect outcomes."

        s_specific = score_filing(specific, lex)
        s_vague = score_filing(vague, lex)
        print(f"  especifico: specificity={s_specific.specificity_score:.2f} vagueness={s_specific.vagueness_score:.2f} tone={s_specific.tone_score:.2f}")
        print(f"  vago:       specificity={s_vague.specificity_score:.2f} vagueness={s_vague.vagueness_score:.2f} tone={s_vague.tone_score:.2f}")
        assert s_specific.tone_score > s_vague.tone_score, "texto especifico deveria pontuar tone_score mais alto que o vago"
        print("  OK: texto especifico pontua tone_score mais alto que o vago, na direcao esperada.")
    finally:
        os.unlink(path)


def case_build_universe():
    print("=" * 78)
    print("[build_universe] Finance excluido por padrao, nao e composicao historica do S&P 500")
    top = edgar.build_universe(n=50)
    assert "Finance" not in {s.sector for s in top}, "Finance deveria estar excluido por padrao (ver EXCLUDED_SECTORS)"
    for s in top[:10]:
        print(f"  {s.symbol:6} ${s.market_cap/1e9:>8.1f}B  {s.sector:<24} {s.name[:30]}")
    caps = [s.market_cap for s in top]
    assert caps == sorted(caps, reverse=True), "deveria vir ordenado por market cap decrescente"

    # exclude_sectors=frozenset() liga o setor de volta - usado quando se
    # quer MEDIR um setor excluido, nao pra rodar o backtest normal.
    with_finance = edgar.build_universe(n=50, exclude_sectors=frozenset())
    assert "Finance" in {s.sector for s in with_finance}
    print("  OK: Finance excluido por padrao, mas disponivel via exclude_sectors=frozenset() pra remedir.")
    print("  Lembrete: isto NAO e composicao do S&P 500 num ponto no tempo (ver edgar.py).")


def case_foreign_filer():
    if not os.environ.get(registry.SEC_CONTACT_ENV):
        print("=" * 78)
        print("[emissor estrangeiro] PULADO - H0_SEC_CONTACT nao configurada")
        return

    print("=" * 78)
    print("[emissor estrangeiro] TSM (Taiwan Semiconductor) - reporta 20-F/6-K, nunca 10-K")
    assert edgar.is_probable_foreign_filer("TSM"), "TSM deveria ser detectado como emissor estrangeiro"
    assert not edgar.is_probable_foreign_filer("AAPL"), "AAPL nao deveria ser marcado como estrangeiro"
    print(
        "  OK: TSM detectado como fora de escopo por elegibilidade (20-F), "
        "nao contabilizado como falha de extracao."
    )


def main() -> None:
    case_extraction_rate()
    case_lookahead_trap()
    case_lm_lexicon_and_score()
    case_build_universe()
    case_foreign_filer()
    print("=" * 78)
    print("Todos os casos rodaram.")


if __name__ == "__main__":
    main()
