# CLAUDE.md — h0

Contexto completo do projeto. Leia inteiro antes de escrever código.

---

## 1. O que é isto

Um pipeline para **testar empiricamente** se pesquisa de qualidade publicada em
fóruns de investimento do Reddit prediz retornos de ações.

**Isto não é um bot de sinais de compra. É um instrumento de medição.**

Essa distinção governa todas as decisões do projeto. O objetivo não é gerar
recomendações — é responder à pergunta "esse sinal existe de forma explorável?"
com dados, e aceitar a resposta mesmo que seja "não". O resultado mais provável
é que não exista, e isso é um desfecho válido do projeto, não um fracasso.

Projeto **pessoal e não-comercial**. Isso não é uma escolha estética: os termos
gratuitos da Reddit Data API proíbem uso comercial, e o autor tem obrigações
contratuais de emprego que exigem que projetos pessoais permaneçam não-comerciais
e fora do setor automotivo. Não sugira monetização, SaaS, venda de sinais ou
qualquer coisa que transforme isto em produto.

**STATUS (ago/2026): o acesso à API do Reddit foi negado permanentemente** (ver
seção 7, etapa 2). O projeto pivotou de "pesquisa amadora de terceiros no
Reddit" para "linguagem de fundamentos vs. linguagem promocional em filings
da própria empresa (SEC EDGAR)". A pergunta muda, mas o instrumento é o
mesmo — `score.py` já classifica qualquer texto por fundamentos vs. pressão
de preço, `prices.py`/`registry.py` já resolvem preço e existência por
ticker. Ver seção 7 para o detalhe completo do pivô.

## 2. Sobre o autor

Bernardo — desenvolvedor full-stack (JS/TS, React/Vite/Tailwind, Supabase,
Vercel), brasileiro, fala português. Confortável com Python mas trabalha
principalmente em TypeScript. Prefere respostas diretas e críticas a respostas
agradáveis. Pediu explicitamente para ser contrariado quando estiver errado.

**Responda em português brasileiro.**

## 3. A tese, e a evidência por trás dela

O projeto não começou de uma intuição. Começou da literatura acadêmica.

**O que NÃO funciona (evidência forte):**

- Popularidade agregada em redes sociais. O ETF BUZZ rastreia as 75 large-caps
  com percepção mais bullish em social media: rendeu **-3,58%** entre abr/2021 e
  mar/2024, contra **+11,58%** do VOO. Underperformance de 15 pontos.
- Contagem simples de menções. Reichenbach & Walther (Digital Finance, 2023):
  estratégia ponderada por posts/dia gera retorno maior mas Sharpe desfavorável,
  com alfa de longo prazo negativo e significativo. Meme stocks inflam no curto
  prazo; os posts não contêm informação sobre sucesso de longo prazo.
- Análise de sentimento. Pesquisa recente encontra correlação fraca entre
  sentimento de social media e preço; volume simples performa melhor.
  **Não implemente análise de sentimento.** É onde projetos assim desperdiçam
  semanas.

**Onde a evidência sugere que PODE haver sinal:**

- Bradley, Hanousek, Jame & Xiao (*Review of Financial Studies*, 2024): relatórios
  de due diligence enfatizando **fundamentos** previam retornos e notícias de
  fluxo de caixa no período pré-GameStop. Relatórios enfatizando **pressão de
  preço** (short interest, squeeze, gamma) não previam. Posts não-research
  (memes, brags) nunca previram nada. Pós-GME a previsibilidade foi eliminada,
  e a queda se concentrou nos relatórios de pressão de preço.
- O mesmo paper construiu um dicionário separando linguagem de fundamentos
  (earnings, revenue, growth rate, store visits) de linguagem de pressão de preço
  (short interest, squeeze, gamma, hedge). **Esse dicionário é a base do nosso
  scorer.**
- Popularidade no Discord prediz volume, volatilidade e retornos futuros, com
  efeito **mais forte em ações menores**. Popularidade no WallStreetBets
  correlaciona com retornos **menores**.

**Conclusão operacional:** não pontuar *quanto* se fala, e sim *que tipo de coisa*
se fala. r/wallstreetbets entra como **feature negativa**, não positiva.

## 4. Estado atual — etapas 1 e 3 de 5 concluídas, etapa 2 morta, etapa 4 replanejada

```
h0/
├── universe.py       PRONTO  7.194 símbolos NASDAQ/NYSE/AMEX + market cap + setor
├── extract.py        PRONTO  extração de tickers com validação e blacklist
├── score.py          PRONTO  scorer fundamentos vs pressão vs esforço
├── prices.py          PRONTO  preço de entrada + retorno forward 30/90/180d vs SPY, cache sqlite
├── registry.py        PRONTO  existência/deslistagem (Alpha Vantage) + CIK e filings (SEC EDGAR)
├── demo.py            PRONTO  testes de sanidade do classificador
├── demo_prices.py     PRONTO  testes de sanidade de preço/registro (9 casos)
├── scripts/
│   └── fetch_universe.sh  baixa os símbolos (rodar mensalmente)
└── data/*.json, *.sqlite  gerado/cacheado, fora do git
```

Rodar: `./scripts/fetch_universe.sh && python3 -m h0.demo && python3 -m h0.demo_prices`

**Variáveis de ambiente opcionais** (`registry.py` degrada graciosamente sem
elas, sem erro): `ALPHAVANTAGE_API_KEY` (registro de deslistagens),
`H0_SEC_CONTACT` (seu e-mail, exigido pela SEC como User-Agent identificável
para `resolve_cik()`/`filing_history()`).

**Resultados do demo (baseline de regressão — se mudarem, algo quebrou):**

| Post | label | research | fund | press | tickers |
|---|---|---|---|---|---|
| DD do CELH, r/SecurityAnalysis | `deep_research` | +14.63 | 11.51 | 0.00 | CELH |
| "GME SQUEEZE 🚀", r/wallstreetbets | `hype` | −19.36 | 0.00 | 15.00 | GME |
| "Thoughts on ASML?" | `casual` | +1.25 | 1.25 | 0.00 | ASML |
| "IT IS ALL GOING UP SO BUY NOW" | `casual` | 0.00 | 0.00 | 0.00 | **nenhum** |

A última linha é o teste mais importante: `IT`, `ALL`, `GO`, `BUY`, `NOW`, `ON`,
`SO` são todos símbolos reais e todos foram corretamente rejeitados.

## 5. Decisões de design — não desfaça sem entender

**Validação contra universo real + blacklist manual.** O bug número um deste tipo
de projeto é contar `IT`, `ALL`, `A`, `DD`, `CEO` como tickers. Todos são
símbolos válidos. `extract.STOPWORD_TICKERS` é a manutenção contínua do projeto:
amplie conforme falsos positivos aparecerem.

**Confiança HIGH vs MEDIUM.** `$NVDA` é inequívoco (HIGH). `NVDA` solto depende
de contexto financeiro próximo (HIGH se houver, MEDIUM se não). Sinais MEDIUM
devem entrar no backtest com **peso menor**, não serem descartados.

**Três eixos independentes no scorer**, nunca colapsados num número só antes do
final: `fundamentals_score`, `pressure_score`, `effort_score`.

**`W_PRESSURE = -1.2`** — pressão penaliza mais do que fundamentos premiam,
porque a evidência pós-GME de que hype correlaciona com retorno pior é mais forte
que a evidência de que DD correlaciona com retorno melhor.

**Piso de densidade de 80 palavras** (`MIN_WORDS_FOR_DENSITY`). Sem ele, um post
de 10 palavras com 1 acerto marca densidade maior que uma DD de 1000 palavras
com 50 acertos.

**Três status de "sem preço" em `prices.py`, não um só — não colapse.**
`NO_DATA` (nenhuma fonte confirma que o ticker existiu — descarta sempre, nos
dois limites), `DELISTED` (deslistagem/falência **confirmada** — retorno
forçado a -1.0) e `UNRECOVERABLE` (EDGAR confirma que a empresa existia, mas
**não** confirma que morreu — retorno fica `None` de propósito, não -1.0).
Misturar `UNRECOVERABLE` com `DELISTED` forçaria -100% em empresas que podem
estar vivas até hoje (viés na direção oposta: "morte fantasma"). Ver seção 7
para como a etapa 4 deve consumir os três.

## 6. Armadilha já encontrada — não repita

Os léxicos foram escritos originalmente como uma string única passada por
`.split()`, contendo expressões de várias palavras. Resultado: `"to the moon"`
virou três entradas separadas — `to`, `the`, `moon` — e **a palavra "the" passou
a contar como sinal de hype de pressão de preço**. Uma DD séria de fundamentos
marcou `press=8.63` sem conter uma única palavra de squeeze.

Por isso os léxicos hoje são **quatro conjuntos explícitos**: `FUNDAMENTALS_UNI`,
`FUNDAMENTALS_BI`, `PRESSURE_UNI`, `PRESSURE_BI`. Ao adicionar termos, coloque no
conjunto certo. Nunca use `.split()` numa lista que contenha bigramas.

## 7. Roadmap

**Etapa 2 — ingestão do Reddit — REJEITADA PERMANENTEMENTE (ago/2026).**
Pedido de acesso à Reddit Data API foi negado: "cannot grant approval because
the submission is not in compliance with Reddit's Responsible Builder Policy
and/or lacks necessary details" — rejeição genérica, sem motivo específico.
**Não reenvie.** A política proíbe explicitamente múltiplos pedidos para o
mesmo caso de uso, e um segundo ticket depois de negativa tende a queimar a
conta em vez de conseguir acesso. Hipótese sobre o motivo (não confirmada):
a pergunta de benefício direto pra comunidade Reddit era o ponto fraco de um
projeto pessoal, e "análise financeira" provavelmente soa como uso comercial
disfarçado independente do que se escreva. Este caminho está morto — a etapa
4 não depende mais dele (ver abaixo). O texto original desta etapa (OAuth,
100 QPM, subs em ordem de peso, r/wallstreetbets como feature negativa) fica
como registro histórico, não como plano ativo.

**IMPORTANTE, ainda relevante se algum dado do Reddit for usado no futuro por
qualquer via:** a política de retenção da Reddit exige remoção de conteúdo
deletado, incluindo identificadores de autor de contas deletadas, com expurgo
recomendado em 48h. Reter conteúdo deletado, mesmo anonimizado, viola os
termos — persista `(ticker, data, research_score, sub, author_hash)`, nunca o
corpo bruto do post indefinidamente.

**Etapa 3 — preços e retorno forward — PRONTA** (`h0/prices.py`, `h0/registry.py`)
- Preço de entrada + retorno em 30/90/180d, sempre contra SPY no mesmo período.
- Cache sqlite com TTL curto (preço ajustado é reescrito retroativamente por
  splits/dividendos novos).
- **Achado central, e o motivo da seção de limites abaixo:** yfinance purga o
  histórico inteiro de tickers realmente falidos (testado contra 14 casos
  reais — SIVB, FRC, NKLA, GOEV, RIDE, PRTY, JCP, SAVE, FFIE, LOTZ, BYON, TUP,
  WEWKQ — zero linhas de dado em todos, mesmo em períodos em que estavam
  sendo negociados). Sem mitigação, isso é survivorship bias silencioso, e
  concentrado justamente nas small caps que o filtro do projeto prioriza —
  a população com mais falência é a mesma onde a tese espera mais sinal.
- **Mitigação parcial testada, não presumida** (`registry.py`): cruza `NO_DATA`
  com Alpha Vantage `LISTING_STATUS` (deslistagem confirmada) e, se isso não
  achar nada, com histórico de filings do EDGAR (existência confirmada, não
  morte). Contra os mesmos 14 casos:

  | Fonte | Achou | Não achou |
  |---|---|---|
  | Alpha Vantage (deslistagem confirmada → `DELISTED`, -100% forçado) | NKLA, GOEV, LOTZ (3) | SIVB, FRC, BBBY, RIDE, PRTY, JCP, SAVE, FFIE, BYON, TUP, WEWKQ (11) |

  **Isto é uma melhoria de cobertura parcial (~21% nos 14 casos testados), não
  uma correção do problema.** Não reabra esse debate sem uma fonte nova (tipo
  CRSP) — os números já foram medidos.
- **Três status, não dois:** `NO_DATA` (nenhuma fonte confirma existência —
  descarta sempre), `DELISTED` (morte confirmada — força -100%),
  `UNRECOVERABLE` (EDGAR confirma existência mas não morte — retorno fica
  `None`, não -100%). Ver seção 5.
- `resolve_cik()` dá o CIK atual (SEC) de um ticker — snapshot de hoje, não
  histórico. Não resolve reuso de ticker sozinho (ex.: BBBY hoje = Beyond
  Inc/ex-Overstock; BBBY pré-2023 = a Bed Bath & Beyond original falida —
  CIKs diferentes, mesmo símbolo). Fica como chave de identidade pra
  comparação futura, não como verificação definitiva.

**Etapa 4 — backtest via SEC EDGAR (plano substituído — não é mais sobre o Reddit)**

Com a etapa 2 morta, o caminho (C) do plano anterior deixa de ser "opção mais
rápida enquanto (A)/(B) ficam bloqueados" e passa a ser **o único plano**.
Isso muda a pergunta do projeto, não só a fonte de dado:

- **Pergunta original:** pesquisa amadora de terceiros no Reddit prediz retorno?
- **Pergunta nova:** linguagem de fundamentos vs. linguagem promocional nos
  **próprios filings da empresa** (10-K, 10-Q, 8-K) prediz retorno?

Não é um consolo forçado — é uma linha de pesquisa estabelecida (análise de
tom em MD&A/earnings calls, com o léxico Loughran-McDonald como padrão da
área). `score.py` já faz essencialmente a mesma coisa com um léxico
artesanal; **antes de escrever `edgar.py`, pesquisar o léxico
Loughran-McDonald e a estrutura da API do EDGAR** — `score.py` provavelmente
deve incorporar o léxico validado em vez do artesanal, e essa é uma decisão
melhor tomada com a literatura na mão, não decidida às pressas aqui.

Vantagem sobre o plano anterior: amostra na casa de centenas de milhares de
documentos em vez de alguns milhares de posts, identidade resolvida por CIK,
sem survivorship bias na fonte de texto (empresas falidas permanecem no
EDGAR pra sempre — só o *preço* delas é que é o problema, resolvido de forma
parcial pela seção acima). Desvantagem: território mais estudado — menos
chance de achar algo inédito, mais chance de só validar o pipeline contra
resultado conhecido. Para um primeiro projeto sério, isso vale mais do que
parece.

`extract.py`, `score.py`, `prices.py`, `registry.py` continuam válidos —
funcionam sobre qualquer texto com data e ticker. Só muda a fonte de
ingestão: em vez do `reddit.py` que nunca vai existir, um `edgar.py`.

### Metodologia de limites (bounds) — obrigatória, não opcional

Cobertura completa de deslistados é o que o CRSP vende, e não existe de
graça — perseguir isso com fontes gratuitas custa semanas e chega a ~60%, não
100%. A saída não é cobertura perfeita, é **reportar o resultado sob os dois
limites**, usando os três status de `prices.py`:

- **Limite otimista:** conta só sinais `OK`. `NO_DATA`, `DELISTED` e
  `UNRECOVERABLE` saem da amostra. É o cenário enviesado a favor da tese.
- **Limite pessimista:** `OK` normal, `DELISTED` e `UNRECOVERABLE` entram
  como -100%. `NO_DATA` continua fora (não há confirmação nem de existência).

**Se o alfa sobrevive aos dois limites, o resultado é robusto a survivorship
bias. Se existe só no limite otimista, é artefato de sobrevivência — e essa é
a conclusão que o projeto precisa poder alcançar**, não um resultado a evitar.

**Critério fixado ANTES de rodar o backtest, não depois de ver o resultado**
(decidir isso depois de olhar os dados é a mesma armadilha da seção 8, só que
mais cedo):

> Se a fração de sinais `NO_DATA` + `DELISTED` + `UNRECOVERABLE` passar de
> **5%** do total de sinais, o backtest não conclui nada — reporta só o
> intervalo entre os dois limites, sem declarar um número único. Se o alfa
> aparecer apenas no limite otimista, o resultado é declarado **não-robusto**,
> mesmo que positivo.

**Etapa 5 — monitoramento ao vivo** — só construir **se** a etapa 4 mostrar sinal
robusto nos dois limites.

### Filtros a implementar (etapa 4)
- excluir ticker que já subiu >30% nos últimos 90 dias (chegou tarde por definição)
- priorizar market cap < $10B (`Security.is_small_cap` já existe)
- detecção de primeira menção (exige banco histórico de filings por empresa)

## 8. Critério de abandono

Se a etapa 4 mostrar alfa nulo ou negativo ajustado a risco, **o projeto está
respondido** e deve ser encerrado. Não parta para otimizar hiperparâmetros até
o resultado ficar positivo — isso é overfit, e o backtest deixa de significar
qualquer coisa.

Os pesos atuais (`W_PRESSURE`, thresholds de label) são chute fundamentado, não
verdade. Devem ser calibrados contra dados históricos — mas **desconfie de
melhora grande**: se otimizar elevar muito o resultado, provavelmente você está
ajustando ruído.

## 9. Como trabalhar neste repo

**Faça:**
- Escreva testes junto com o código; `demo.py` é a suíte de regressão.
- Comente o *porquê*, não o *o quê*.
- Aponte quando uma decisão minha estiver errada, com o motivo.
- Trate resultados negativos como informação válida.

**Não faça:**
- Não implemente análise de sentimento (ver seção 3).
- Não colapse os três eixos do scorer num número antes do estágio final.
- Não sugira transformar isto em produto, SaaS ou serviço pago.
- Não otimize hiperparâmetros contra o resultado desejado.
- Não reporte retorno sem benchmark.
- Não me diga que uma estratégia "vai funcionar". Nenhuma evidência disponível
  suporta essa afirmação, e a evidência disponível sugere o contrário.
- Não reenvie o pedido de acesso à API do Reddit (ver seção 7, etapa 2) —
  a política proíbe múltiplos pedidos pro mesmo caso de uso.
- Não rode o backtest da etapa 4 sem reportar os dois limites (bounds); não
  declare um número único de alfa se a fração NO_DATA+DELISTED+UNRECOVERABLE
  passar de 5% (ver seção 7).
- Não escreva `edgar.py` sem antes pesquisar o léxico Loughran-McDonald e a
  estrutura real da API do EDGAR (ver seção 7, etapa 4).

## 10. Nota final

Nada neste repositório é recomendação de investimento. Mesmo que o backtest
mostre alfa, isso não implica que a estratégia funcione fora da amostra. Sistemas
com edge estatístico real erram na maioria das vezes, e qualquer aplicação
eventual disto pertenceria a uma posição pequena ao lado de um núcleo indexado —
nunca a uma realocação de portfólio.
