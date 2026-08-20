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

## 3b. A hipótese revisada (ago/2026)

A tese original era sobre pesquisa amadora de terceiros no Reddit. Com o acesso
à API negado e os dumps torrent proibidos pela Responsible Builder Policy, a
fonte muda para documentos que a própria empresa arquiva na SEC.

**Isso não é a mesma pergunta com outra fonte. A pergunta muda, e isso precisa
estar explícito para não confundirmos os dois resultados.**

| | Tese original (morta) | Tese revisada (ativa) |
|---|---|---|
| Fonte | posts de terceiros no Reddit | filings da própria empresa (EDGAR) |
| Eixo positivo | ênfase em fundamentos | especificidade quantificada |
| Eixo negativo | pressão de preço (squeeze, gamma) | vagueza, hedging, linguagem promocional |
| Data do evento | data do post (aproximada) | data de aceitação do filing (exata) |
| Identidade | ticker (ambíguo, reciclável) | CIK (único, permanente) |

Formulação: **linguagem específica e quantificada em filings periódicos prediz
retorno anormal subsequente; linguagem vaga e hedged prediz o contrário.**

### Custo intelectual, declarado

Este é terreno mais pisado que o do Reddit. Loughran & McDonald (*Journal of
Finance*, 2011, "When is a Liability not a Liability?") é o paper fundador da
análise textual em finanças e já documentou relação entre tom em 10-K e
retornos. **O resultado provável é replicar um efeito conhecido e pequeno, não
descobrir um novo.** Isso continua sendo valioso: validar o pipeline contra um
resultado estabelecido é o teste mais forte que ele pode passar. Mas não
devemos apresentar uma replicação como descoberta.

### Ganho metodológico

O problema de survivorship bias da etapa 3 encolhe substancialmente. O EDGAR
mantém filings de empresas falidas permanentemente, então `UNRECOVERABLE` deixa
de ser um buraco cego e passa a ser um caso com data de morte estimável (data do
último filing). A tabela 3/14 da Alpha Vantage continua valendo para preço, mas
não para existência.

## 4. Estado atual — etapas 1, 3 e 2' de 5 concluídas, etapa 2 (Reddit) morta

```
h0/
├── universe.py       PRONTO  7.194 símbolos NASDAQ/NYSE/AMEX + market cap + setor
├── extract.py        PRONTO  extração de tickers com validação e blacklist
├── score.py          PRONTO  scorer de posts (fundamentos/pressão/esforço) +
│                              score_filing() de filings (especificidade/vagueza)
├── prices.py         PRONTO  preço de entrada + retorno forward 30/90/180d vs SPY, cache sqlite
├── registry.py       PRONTO  existência/deslistagem (Alpha Vantage) + CIK e filings (SEC EDGAR)
├── lexicon_lm.py      PRONTO  carregador do dicionário Loughran-McDonald (CSV local, não versionado)
├── edgar.py            PRONTO  universo, lista de 10-Ks, download + extração do Item 7 (MD&A)
├── demo.py            PRONTO  testes de sanidade do classificador
├── demo_prices.py     PRONTO  testes de sanidade de preço/registro (9 casos)
├── demo_edgar.py       PRONTO  testes de sanidade EDGAR (bate em rede real - ver abaixo)
├── scripts/
│   └── fetch_universe.sh  baixa os símbolos (rodar mensalmente)
└── data/*.json, *.sqlite  gerado/cacheado, fora do git
```

Rodar: `./scripts/fetch_universe.sh && python3 -m h0.demo && python3 -m h0.demo_prices && python3 -m h0.demo_edgar`

**Variáveis de ambiente opcionais** (tudo degrada graciosamente sem elas, sem
erro): `ALPHAVANTAGE_API_KEY` (registro de deslistagens), `H0_SEC_CONTACT`
(seu e-mail, exigido pela SEC como User-Agent identificável — usado por
`resolve_cik()`, `filing_history()` e **todo o `edgar.py`**),
`H0_LM_DICTIONARY_PATH` (caminho local do CSV Loughran-McDonald — sem isso
`score_filing()` não tem eixo de vagueza; ver seção 11).

**Taxa de extração do Item 7 — 50% era bloqueador, não detalhe de
qualidade. Corrigido e remedido por setor antes de tocar na etapa 4.**

Rodada 1 (10 10-Ks reais, `demo_edgar.py`, 2026-08-20): 5/10. A causa não
era conteúdo variável — era o `BeautifulSoup.get_text("\n")` quebrando
cabeçalho e título em linhas separadas por causa de tags inline entre os
dois (WMT, GOOGL, AMZN, PG), mesmo sem quebra visual no documento original.
Corrigido em `edgar._header_candidates()`: o sinal certo pra distinguir
cabeçalho real de entrada de índice não é "título na mesma linha", é **o
que vem depois do título** — índice tem número de página isolado logo em
seguida, cabeçalho real tem prosa. Rodada 2 (mesmas 10 empresas): **9/10**,
única falha JPM (estrutural, ver abaixo).

**Rodada 3 — taxa por setor, 64 empresas em 11 setores (não agregada, por
pedido explícito: 50% global podia ser 95% em tecnologia e 5% em bancos, e
só a taxa agregada não mostra isso):**

| Setor | Taxa | Amostra | Decisão |
|---|---|---|---|
| Technology | 100% (5/5) | ok | incluído |
| Industrials | 100% (5/5) | ok | incluído |
| Utilities | 100% (6/6) | ok | incluído |
| Consumer Staples | 100% (4/4) | pequena | incluído |
| Consumer Discretionary | 83% (5/6) | ok | incluído |
| Telecommunications | 83% (5/6) | ok | incluído |
| Health Care | 80% (4/5) | ok | incluído |
| Basic Materials | 75% (3/4) | pequena | **incluído com ressalva** — remedir com amostra maior |
| Real Estate | 67% (2/3) | pequena | **amostra insuficiente** — não decidir ainda |
| Energy | 50% (1/2) | pequena | **amostra insuficiente** — não decidir ainda |
| **Finance** | **50% (2/4)** | ok | **EXCLUÍDO por padrão** (`edgar.EXCLUDED_SECTORS`) |

Total nos setores medidos com amostra adequada (exclui Real Estate/Energy
por N pequeno): ~84% — perto do piso de 85%, mas a decisão setor-a-setor é
o que importa, não a média.

**Finance é o único caso com evidência forte o bastante pra excluir agora**:
50% não é ruído de amostra pequena, é a mesma causa estrutural do JPM — MD&A
incorporada por referência a um "Financial Review" fora da numeração de
Item, convenção do setor bancário inteiro (relatório anual combinado), não
um bug de parsing. Perseguir isso com mais regex geraria extração parcial
*errada* (pior que ausência limpa). `edgar.build_universe()` exclui Finance
por padrão; `exclude_sectors=frozenset()` liga de volta pra quem quiser
remedir.

**Achado adicional, não esperado**: boa parte dos "sem filings" originais
não eram falha nenhuma — eram **emissores privados estrangeiros** (TSM, TM,
NVS, HSBC, RY, SHEL, BHP, TTE, BUD, SONY, RIO, AEM, BN), que reportam sob
20-F/6-K, nunca 10-K. É elegibilidade de escopo (só 10-K nesta v1), não
qualidade de extração — `edgar.is_probable_foreign_filer()` detecta isso e
não deve contar na taxa de extração medida.

**Critério fixado agora, antes do backtest** (mesmo espírito do 5% da etapa
3): setor com taxa abaixo de 85% **depois** da normalização, com amostra
adequada (N≥5 nesta medição), sai do universo por design e é declarado como
escopo excluído — não é tratado como falha a esconder. A taxa final por
setor incluído entra no relatório do backtest. Real Estate e Energy ficam
pendentes até uma amostra maior — não decidir com N=2/N=3.

**Sobre XOM (achado da rodada 1, ainda não resolvido — risco estrutural, não
de qualidade de extração)**: `resolve_cik("XOM")` não retorna nenhum 10-K
porque o CIK atual do ticker é uma holding nova (reorganização societária
recente, forma `8-K12B`), e o histórico de décadas está sob o CIK antigo da
Exxon Mobil Corp. **É mais grave que o caso BBBY**: lá a identidade quebrava
a atribuição de um sinal pontual; aqui ela apaga décadas de histórico de
filings silenciosamente. A correção estrutural correta — ainda não
implementada — é construir o universo por **CIK como chave primária**, não
por ticker: se a entrada do pipeline for uma lista de CIKs em vez de
símbolos, reorganizações societárias deixam de importar pra montagem do
universo (`formerNames` no submissions ajuda a reconciliar casos
individuais, mas trocar a chave é a solução real). Mesma conclusão a que a
etapa 3 já tinha chegado por outro caminho (CIK > ticker pra identidade).
Não expandir `build_universe()` pra produção sem isso.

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
- Não use a data de período fiscal como data de evento em filings — use a
  data de aceitação (`acceptanceDateTime`). Ver seção 11, armadilha crítica.
- Não trate uma replicação do efeito de Loughran-McDonald 2011 como
  descoberta nova (ver seção 3b).
- Não embuta/redistribua o dicionário Loughran-McDonald no repositório — a
  licença exige uso acadêmico/pessoal; cada usuário baixa o próprio arquivo
  (ver seção 11).
- Não inclua Finance no universo do backtest sem remedir a taxa de
  extração primeiro — 50% medido tem causa estrutural conhecida (seção 4),
  não é ruído de amostra.
- Não decida incluir/excluir Real Estate ou Energy com a amostra atual
  (N=2/N=3) — meça de novo com N≥5 antes de decidir (seção 4).
- Não rode a etapa 4 com `build_universe()` chaveado por ticker sem pelo
  menos registrar o risco do caso XOM (seção 4) — a correção estrutural
  (universo por CIK) ainda não foi implementada.

## 10. Nota final

Nada neste repositório é recomendação de investimento. Mesmo que o backtest
mostre alfa, isso não implica que a estratégia funcione fora da amostra. Sistemas
com edge estatístico real erram na maioria das vezes, e qualquer aplicação
eventual disto pertenceria a uma posição pequena ao lado de um núcleo indexado —
nunca a uma realocação de portfólio.

## 11. Etapa 2' — ingestão via SEC EDGAR

### Léxico: Loughran-McDonald

Fonte oficial: https://sraf.nd.edu/loughranmcdonald-master-dictionary/

**Licença: gratuito para uso em pesquisa acadêmica; uso comercial exige
licença** via loughranmcdonald@gmail.com. Este projeto é pessoal e
não-comercial (ver seção 1), o que se enquadra — mas isso reforça que o
projeto não pode ser monetizado sem antes resolver o licenciamento. **Não
embuta o CSV do dicionário no repositório** — cada pessoa baixa o próprio
arquivo do site oficial; `h0/lexicon_lm.py` carrega de um caminho local
(`H0_LM_DICTIONARY_PATH`), nunca de uma cópia versionada.

Categorias e tamanhos aproximados: negative (2.355), positive (354),
uncertainty (297), litigious (903), constraining (184), superfluous (56),
interesting (68), modais fortes/moderados/fracos. Cada célula do CSV traz o
ano em que a palavra entrou na categoria (0 = não pertence; um valor negativo
indica o ano em que foi removida — não conta como membro atual).

**LM não substitui `score.py` diretamente.** LM é léxico de *sentimento*
(negativo/positivo/incerteza); `score.py` mede fundamentos vs. pressão de
preço, eixo que não existe em filings. O mapeamento correto, implementado em
`score_filing()`:

- `fundamentals_score` → **especificidade**: densidade de números
  financeiros, métricas nomeadas, valores absolutos. Reaproveita
  `_FINANCIAL_NUM` de `score.py`, que já funciona.
- `pressure_score` → **vagueza**: LM `uncertainty` + modais fracos. É o
  análogo honesto do hype num documento formal.
- `effort_score` → **removido**. Filing tem formato obrigatório; extensão e
  estrutura não sinalizam esforço como num post de fórum.

Atenção à assimetria do LM: 2.355 negativas contra 354 positivas. Normalizar
por tamanho de categoria, não comparar contagens brutas.

### API do EDGAR

Sem autenticação e sem API key. Domínio público.

**User-Agent obrigatório.** Requisição sem ele retorna 403. Formato: nome ou
projeto + e-mail de contato. Usar a variável `H0_SEC_CONTACT` que já existe
em `registry.py`.

**Rate limit: 10 requisições por segundo por IP**, válido em todos os
domínios do EDGAR (data.sec.gov, efts.sec.gov, www.sec.gov). Usar delay de
**0,12s** — tentar acertar exatamente 0,1s encosta na fronteira e gera 429.
Exceder pode resultar em bloqueio temporário do IP. Compartilhar o mesmo
limitador entre `registry.py` e `edgar.py` — os dois batem nos mesmos
domínios.

**Ordem obrigatória de chamadas:** ticker → CIK → submissions → documento.
Pular direto para XBRL sem checar o registro de submissions é a causa mais
comum de resultado vazio inexplicável.

Endpoints:
- `https://www.sec.gov/files/company_tickers.json` → mapa ticker→CIK
- `https://data.sec.gov/submissions/CIK{cik_10_digitos}.json` → histórico completo
- `https://www.sec.gov/Archives/edgar/data/{cik}/{accession_sem_hifens}/{primaryDocument}`
- `https://efts.sec.gov/LATEST/search-index?q=...&forms=10-K&startdt=&enddt=` → full-text

CIK é zero-padded para 10 dígitos na URL de submissions, sem padding no
Archives. Não adivinhar o nome do documento primário se ele não vier nos
metadados.

### ARMADILHA CRÍTICA — look-ahead bias

**Usar a data de aceitação do filing (`acceptanceDateTime`), nunca a data de
fim do período fiscal (`reportDate`).**

Um 10-K do exercício encerrado em dez/2023 pode ser aceito em fev/2024. Usar
dezembro como data de entrada significa negociar com informação que ainda não
era pública — look-ahead bias, e ele infla o resultado de forma que passa
despercebida.

Esta é a versão EDGAR do erro que a seção 6 documenta para os léxicos: parece
detalhe, contamina tudo.

### Escopo inicial — deliberadamente estreito

- Formulário: **10-K apenas** (não 10-Q, não 8-K)
- Seção: **MD&A, Item 7** (não o documento inteiro)
- Universo: **~200 empresas**, 2015–2023. `build_universe()` usa as maiores
  por market cap em `universe.py` **hoje** como proxy — não é composição
  histórica do S&P 500 num ponto no tempo (isso exigiria uma fonte separada
  de composição de índice por data). Documentar essa limitação: uma empresa
  que era grande em 2015 e encolheu/faliu desde então pode não entrar no
  universo, o que reintroduz uma forma de viés de seleção parente do
  survivorship bias da etapa 3.
- Justificativa: grande o bastante para significância estatística, pequeno o
  bastante para rodar em horas. Expandir depois é trivial; descobrir um bug
  de parsing depois de 40 mil documentos, não.

Extrair Item 7 de HTML de 10-K é notoriamente irregular entre empresas e
anos. **Validar a extração manualmente em ~10 filings antes de rodar em
lote**, e registrar a taxa de falha de extração como métrica de qualidade —
se a falha for alta e não aleatória (concentrada em empresas menores ou anos
antigos, por exemplo), isso é viés de seleção novo, primo do survivorship.
Reportar como se reportou a tabela 3/14 da etapa 3.

### Não faça

- Não use o documento 10-K inteiro na v1 — boilerplate legal domina a
  contagem e afoga o sinal.
- Não compare contagens brutas entre categorias LM sem normalizar.
- Não use data de período como data de evento (ver armadilha crítica).
- Não expanda o universo antes de a taxa de extração do Item 7 estar medida.
- Não trate replicação de LM 2011 como descoberta nova.
