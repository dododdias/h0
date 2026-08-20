# h0

Pipeline para testar se pesquisa de qualidade no Reddit prediz retorno de acoes.

**Isto nao e um bot de sinais.** E um instrumento de medicao. A ordem correta e:
backtest primeiro, dashboard depois - e so se o backtest mostrar alguma coisa.

## Estado atual (etapa 1 de 4)

| Modulo | Status | O que faz |
|---|---|---|
| `universe.py` | pronto | 7.194 simbolos NASDAQ/NYSE/AMEX com market cap e setor |
| `extract.py` | pronto | extrai tickers, valida contra universo real, filtra falsos positivos |
| `score.py` | pronto | classifica post: fundamentos vs pressao de preco vs esforco |
| ingestao Reddit | pendente | etapa 2 |
| dados de preco | pendente | etapa 3 |
| backtest | pendente | etapa 4 |

## Rodando

```bash
./scripts/fetch_universe.sh    # atualiza simbolos (rodar mensalmente)
python3 -m h0.demo    # roda os testes de sanidade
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

## Proximas etapas

**Etapa 2 - ingestao.** OAuth Reddit (free tier: 100 QPM, nao-comercial, exige
aprovacao sob a Responsible Builder Policy de jun/2026). Subs em ordem de peso:
r/SecurityAnalysis, r/ValueInvesting, r/investing, r/stocks. **r/wallstreetbets
entra como feature negativa, nao positiva.**

**Etapa 3 - precos.** Para cada sinal: preco na data do post, e retorno forward
em 30/90/180 dias. Benchmark contra SPY no mesmo periodo (retorno absoluto sem
benchmark nao diz nada num bull market).

**Etapa 4 - backtest em arquivo historico.** Nao esperar 6 meses coletando.
Existem arquivos torrent de comentarios do Reddit cobrindo 2012+. Rodar o
classificador sobre 2015-2023 e medir alfa.

### Filtros que faltam implementar

- excluir ticker que ja subiu >30% nos ultimos 90 dias (chegou tarde por definicao)
- priorizar market cap < $10B (`Security.is_small_cap` ja existe)
- deteccao de primeira mencao (exige o banco historico da etapa 2)
- reputacao de autor por track record (exige 12 meses de dados)

## Criterio de abandono

Se o backtest da etapa 4 mostrar alfa nulo ou negativo ajustado a risco, o
projeto esta respondido: o sinal nao existe de forma explotavel. Isso e um
resultado valido, nao um fracasso - e o resultado mais provavel, dado que o
ETF BUZZ, que rastreia percepcao bullish em redes sociais, rendeu -3,58% entre
abr/2021 e mar/2024 contra +11,58% do VOO.

Nada aqui e recomendacao de investimento.
