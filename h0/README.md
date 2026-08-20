# h0

Pipeline para testar se linguagem de fundamentos vs. linguagem promocional
prediz retorno de acoes. Comecou testando pesquisa amadora do Reddit;
pivotou para filings da SEC (EDGAR) depois que o acesso a API do Reddit foi
negado permanentemente (ago/2026) - ver CLAUDE.md secoes 1 e 7 para o
historico completo do pivo.

**Isto nao e um bot de sinais.** E um instrumento de medicao. A ordem correta e:
backtest primeiro, dashboard depois - e so se o backtest mostrar alguma coisa.

## Estado atual

| Modulo | Status | O que faz |
|---|---|---|
| `universe.py` | pronto | 7.194 simbolos NASDAQ/NYSE/AMEX com market cap e setor |
| `extract.py` | pronto | extrai tickers, valida contra universo real, filtra falsos positivos |
| `score.py` | pronto | classifica posts (fundamentos/pressao/esforco) + `score_filing()` p/ filings |
| `prices.py` | pronto | preco de entrada + retorno forward 30/90/180d vs SPY, cache sqlite |
| `registry.py` | pronto | existencia/deslistagem (Alpha Vantage) + CIK e filings (SEC EDGAR) - opcional |
| `lexicon_lm.py` | pronto | carrega o dicionario Loughran-McDonald de um CSV local - opcional |
| `edgar.py` | pronto | universo, lista de 10-Ks, download + extracao do Item 7 (MD&A) |
| ingestao Reddit | **rejeitada permanentemente** | nao reenviar - ver CLAUDE.md secao 7 |
| backtest | pendente | etapa 4, com metodologia de limites (bounds) obrigatoria |

## Rodando

```bash
pip install -r requirements.txt
./scripts/fetch_universe.sh    # atualiza simbolos (rodar mensalmente)
python3 -m h0.demo             # testes de sanidade do classificador
python3 -m h0.demo_prices      # testes de sanidade do modulo de precos
python3 -m h0.demo_edgar       # testes EDGAR - bate em rede real, precisa de H0_SEC_CONTACT
```

## Decisoes de design e o porque

**Validacao contra universo real + blacklist.** O bug numero um desse tipo de
projeto e contar `IT`, `ALL`, `ON`, `A`, `DD` como tickers. Todos sao simbolos
validos. A blacklist em `extract.STOPWORD_TICKERS` e a manutencao continua do
projeto - ampliar conforme falsos positivos aparecem.

**Confianca HIGH vs MEDIUM.** `$NVDA` e inequivoco. `NVDA` solto depende de
contexto financeiro proximo. Sinais MEDIUM devem entrar no backtest com peso
menor, nao serem descartados.

**Nao pontuar volume, pontuar tipo.** A base da abordagem: Bradley, Hanousek,
Jame & Xiao (Review of Financial Studies, 2024) mostraram que DD de fundamentos
previa retornos pre-GME, enquanto relatorios de pressao de preco nao previam, e
posts nao-research nunca previram nada. Dai os tres eixos separados.

**Pressao penaliza mais que fundamentos premia** (`W_PRESSURE = -1.2`). Pos-GME
a evidencia de que hype correlaciona com retorno pior e mais forte que a
evidencia de que DD correlaciona com retorno melhor.

**Sem analise de sentimento.** Pesquisa recente encontra correlacao fraca entre
sentimento de redes sociais e preco, com volume simples performando melhor.
Sentimento e onde projetos desse tipo desperdicam semanas.

**Piso de densidade (80 palavras).** Sem ele, um post de 10 palavras com 1
acerto marca densidade maior que uma DD de 1000 palavras com 50 acertos.

**Preco ajustado com auto_adjust=True, cache com TTL curto.** O fechamento
ajustado (splits + dividendos) e recalculado retroativamente toda vez que uma
nova acao corporativa acontece - um split hoje reescreve o preco ajustado de
anos atras. O cache sqlite (`data/prices_cache.sqlite`, fora do git) tem TTL
de 7 dias por causa disso. Ver `prices.py` para o detalhe.

**Deslistagem nunca vira NaN silencioso.** Se um sinal tem preco de entrada
mas o horizonte de saida nao tem preco nenhum e ja deveria ter acontecido, o
retorno e forcado a -100% (`Status.DELISTED`), nao descartado - descartar
infla o resultado por survivorship bias. Limitacao real descoberta testando:
o yfinance tende a purgar o historico inteiro de simbolos realmente falidos
(testado com SIVB, FRC, NKLA e outros - todos zero linhas mesmo em periodos
em que estavam sendo negociados), entao a falencia real geralmente aparece
como `NO_DATA` na entrada, nao como `DELISTED`. Ver `prices.py` item 3.

**Tres status de "sem preco", nao dois.** `NO_DATA` (nenhuma fonte confirma
existencia - descarta sempre), `DELISTED` (deslistagem confirmada via Alpha
Vantage - forca -100%), `UNRECOVERABLE` (EDGAR confirma existencia mas nao
morte - retorno fica `None` de proposito, nao -100%; forcar seria viesar na
direcao oposta - "morte fantasma" de empresas que podem estar vivas ate
hoje). Testado contra os 14 casos do item 3: Alpha Vantage achou 3 (NKLA,
GOEV, LOTZ), nao achou 11 - entre eles SIVB, FRC e BBBY, que motivaram a
mudanca. **E uma melhoria de cobertura parcial (~21%), nao uma correcao do
problema.** Ambas as fontes sao opcionais: sem `ALPHAVANTAGE_API_KEY`/
`H0_SEC_CONTACT` no ambiente, o modulo cai de volta no comportamento antigo
sem erro. `resolve_cik()` tambem da o CIK atual via SEC EDGAR - snapshot de
hoje, nao historico (nao resolve reuso de ticker tipo BBBY sozinho).

**Extracao do Item 7 (MD&A) e heuristica - 50% inicial era bloqueador, nao
detalhe de qualidade.** `demo_edgar.py` mediu 5/10 numa primeira rodada; a
causa era `BeautifulSoup.get_text("\n")` quebrando cabecalho e titulo em
linhas separadas por tags inline, nao variacao de conteudo. Corrigido
(o sinal certo pra distinguir indice de cabecalho real e o que vem DEPOIS
do titulo, nao se o titulo esta na mesma linha) - **9/10 na rodada
seguinte**, unica falha JPM (estrutural, ver abaixo).

**Taxa medida POR SETOR (64 empresas, 11 setores), nao agregada** - taxa
global esconde exatamente o padrao que importa (podia ser 95% em tech e 5%
em bancos). `Finance` mediu 50% com causa estrutural clara - MD&A
incorporada por referencia e convencao do setor bancario inteiro, mesmo
motivo do JPM - e fica **excluido do universo por padrao**
(`edgar.EXCLUDED_SECTORS`, `build_universe(exclude_sectors=frozenset())`
liga de volta). Technology/Industrials/Utilities/Consumer Staples ficaram
em 100%; Real Estate e Energy tem amostra pequena demais (N=2/N=3) pra
decidir - nao decida sem remedir. Tabela completa em CLAUDE.md secao 4.

Achado lateral que a rodada por setor revelou: boa parte dos "sem filings"
originais eram **emissores privados estrangeiros** (TSM, HSBC, Shell, etc. -
reportam 20-F/6-K, nunca 10-K) - elegibilidade de escopo, nao falha de
extracao. `edgar.is_probable_foreign_filer()` detecta isso.

**XOM continua sem resolver (nao e falha de extracao, e falha de
identidade)**: o CIK atual do ticker e uma holding nova (reorganizacao
societaria recente), e o historico de decadas fica sob o CIK antigo - mesmo
limite de "CIK e snapshot de hoje" que ja afeta BBBY, so que aqui apaga
historico inteiro em vez de so confundir atribuicao pontual. A correcao
estrutural (universo chaveado por CIK, nao por ticker) ainda nao foi
implementada - ver CLAUDE.md secao 4.

**Loughran-McDonald nao substitui `score.py` diretamente.** LM e lexico de
*sentimento*; `score.py` mede fundamentos vs. pressao de preco, eixo que nao
existe em filings. `score_filing()` mapeia diferente: especificidade
(reaproveita `_FINANCIAL_NUM`) vs. vagueza (LM uncertainty + modais fracos).
Sem `effort_score` - filing tem formato obrigatorio. **Licenca academica/
pessoal**: o CSV do dicionario nunca e commitado, cada pessoa baixa o
proprio em sraf.nd.edu e aponta `H0_LM_DICTIONARY_PATH`.

## Proximas etapas

**Etapa 2 - ingestao do Reddit: rejeitada permanentemente (ago/2026).** Pedido
negado pela Reddit Data Team, rejeicao generica. **Nao reenviar** - a politica
proibe multiplos pedidos pro mesmo caso de uso. Caminho morto.

**Etapa 4 - backtest via SEC EDGAR** (plano substituido, nao mais sobre o
Reddit). Com a etapa 2 morta e a 2' (`edgar.py`) pronta, falta so o backtest
em si: rodar `score_filing()` sobre o universo de `build_universe()` +
`prices.py`/`registry.py` pra preco e existencia, medir alfa. **Metodologia
de limites (bounds) obrigatoria**: reportar o resultado sob o limite
otimista (descarta NO_DATA/DELISTED/UNRECOVERABLE) e o pessimista
(DELISTED/UNRECOVERABLE como -100%) - se o alfa so aparece no otimista, e
artefato de sobrevivencia, nao sinal real. Critério fixado antes de rodar: se
mais de 5% dos sinais cair em NO_DATA+DELISTED+UNRECOVERABLE, o backtest nao
conclui nada. Ver CLAUDE.md secoes 7 e 11 para o detalhe completo.

### Filtros que faltam implementar

- excluir ticker que ja subiu >30% nos ultimos 90 dias (chegou tarde por definicao)
- priorizar market cap < $10B (`Security.is_small_cap` ja existe)
- deteccao de primeira mencao (exige banco historico de filings por empresa)

## Criterio de abandono

Se o backtest da etapa 4 mostrar alfa nulo ou negativo ajustado a risco (ou
so aparecer no limite otimista - ver acima), o projeto esta respondido: o
sinal nao existe de forma explotavel. Isso e um resultado valido, nao um
fracasso - e o resultado mais provavel, dado que o ETF BUZZ, que rastreia
percepcao bullish em redes sociais, rendeu -3,58% entre abr/2021 e mar/2024
contra +11,58% do VOO.

Nada aqui e recomendacao de investimento.
