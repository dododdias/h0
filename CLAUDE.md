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

## 4. Estado atual — etapa 1 de 5, concluída e validada

```
h0/
├── universe.py          PRONTO  7.194 símbolos NASDAQ/NYSE/AMEX + market cap + setor
├── extract.py           PRONTO  extração de tickers com validação e blacklist
├── score.py             PRONTO  scorer fundamentos vs pressão vs esforço
├── demo.py              PRONTO  testes de sanidade
├── scripts/
│   └── fetch_universe.sh  baixa os símbolos (rodar mensalmente)
└── data/*.json          gerado por fetch_universe.sh, fora do git
```

Rodar: `./scripts/fetch_universe.sh && python3 -m h0.demo`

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

**Etapa 2 — ingestão do Reddit** (bloqueada, aguardando aprovação)
- OAuth, free tier: 100 QPM por client ID, não-comercial.
- Sob a Responsible Builder Policy (jun/2026), aprovação prévia é obrigatória.
  Pedido já submetido ou a submeter via formulário oficial. Pode ser negado.
- User-Agent obrigatório no formato `<platform>:<app ID>:<version> (by /u/user)`.
  Usar: `python:com.h0.research:v0.1.0 (by /u/<username>)`.
- Subs em ordem de peso: r/SecurityAnalysis, r/ValueInvesting, r/investing,
  r/stocks. **r/wallstreetbets como feature negativa.**

**IMPORTANTE — política de retenção da Reddit afeta o schema.** A Reddit exige
remoção de qualquer conteúdo deletado da plataforma, incluindo identificadores de
autor de contas deletadas, e recomenda expurgo rotineiro em 48h. Reter conteúdo
deletado, mesmo anonimizado, viola os termos. **Portanto: persista
`(ticker, data, research_score, sub, author_hash)` — não persista o corpo bruto
do post indefinidamente.** O backtest não precisa do texto original.

**Etapa 3 — preços e retorno forward** (não bloqueada, fazer primeiro)
- Para cada sinal: preço na data do post; retorno em 30/90/180 dias.
- **Sempre contra benchmark (SPY).** Retorno absoluto num bull market não diz nada.
- Cuidado com survivorship bias: incluir tickers deslistados/falidos, senão os
  resultados ficam artificialmente bons.

**Etapa 4 — backtest em arquivo histórico** (não bloqueada, é o coração)
- Não esperar 6 meses coletando dados ao vivo. Existem dumps torrent de
  comentários do Reddit cobrindo 2012+, fora da API.
- Rodar o classificador sobre 2015–2023 e medir alfa ajustado a risco.
- Reportar Sharpe, drawdown máximo, e alfa vs. fatores comuns — não só retorno.

**Etapa 5 — monitoramento ao vivo** — só construir **se** a etapa 4 mostrar sinal.

### Filtros a implementar (etapa 3/4)
- excluir ticker que já subiu >30% nos últimos 90 dias (chegou tarde por definição)
- priorizar market cap < $10B (`Security.is_small_cap` já existe)
- detecção de primeira menção (exige banco histórico)
- reputação de autor por track record (exige ~12 meses de dados)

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

## 10. Nota final

Nada neste repositório é recomendação de investimento. Mesmo que o backtest
mostre alfa, isso não implica que a estratégia funcione fora da amostra. Sistemas
com edge estatístico real erram na maioria das vezes, e qualquer aplicação
eventual disto pertenceria a uma posição pequena ao lado de um núcleo indexado —
nunca a uma realocação de portfólio.
