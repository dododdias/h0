"""
Carregador do dicionario Loughran-McDonald (LM) - NAO redistribui o dado.

Fonte oficial: https://sraf.nd.edu/loughranmcdonald-master-dictionary/

LICENCA: gratuito para uso academico/pessoal; uso comercial exige licenca
via loughranmcdonald@gmail.com (CLAUDE.md secao 11). Por isso este modulo
so LE um CSV que voce baixa e mantem localmente - o arquivo nunca e commitado
neste repositorio (ver .gitignore) nem embutido aqui como lista de palavras.

Formato esperado (o arquivo oficial "LoughranMcDonald_MasterDictionary_*.csv"):
coluna "Word" com a palavra, e uma coluna por categoria (Negative, Positive,
Uncertainty, Litigious, Constraining, Superfluous, Interesting, e os modais -
Strong_Modal/Moderate_Modal/Weak_Modal OU uma unica coluna "Modal" com
1/2/3). Cada celula de categoria traz o ANO em que a palavra entrou na lista
(0 = nao pertence; um valor negativo indica o ano em que foi REMOVIDA - nao
conta como membro atual). Este loader detecta os nomes de coluna por
correspondencia case-insensitive em vez de depender de posicao exata, porque
versoes diferentes do arquivo (o site atualiza o ano no proprio nome do CSV)
podem variar levemente a grafia.
"""

import os
from dataclasses import dataclass, field

import pandas as pd

LM_DICTIONARY_PATH_ENV = "H0_LM_DICTIONARY_PATH"

# Nomes de coluna aceitos por categoria (case-insensitive). Modal e tratado
# a parte porque o arquivo oficial variou entre "uma coluna por modal" e
# "uma coluna Modal com 1/2/3" em versoes diferentes.
_CATEGORY_COLUMNS = {
    "negative": ["negative"],
    "positive": ["positive"],
    "uncertainty": ["uncertainty"],
    "litigious": ["litigious"],
    "constraining": ["constraining"],
    "superfluous": ["superfluous"],
    "interesting": ["interesting"],
}
_WEAK_MODAL_COLUMNS = ["weak_modal"]
_STRONG_MODAL_COLUMNS = ["strong_modal"]


@dataclass
class LMLexicon:
    negative: frozenset[str] = field(default_factory=frozenset)
    positive: frozenset[str] = field(default_factory=frozenset)
    uncertainty: frozenset[str] = field(default_factory=frozenset)
    litigious: frozenset[str] = field(default_factory=frozenset)
    constraining: frozenset[str] = field(default_factory=frozenset)
    superfluous: frozenset[str] = field(default_factory=frozenset)
    interesting: frozenset[str] = field(default_factory=frozenset)
    weak_modal: frozenset[str] = field(default_factory=frozenset)
    strong_modal: frozenset[str] = field(default_factory=frozenset)

    @property
    def vagueness(self) -> frozenset[str]:
        """uncertainty + modais fracos - o analogo honesto do hype num
        documento formal (ver CLAUDE.md secao 11, mapeamento LM -> score_filing)."""
        return self.uncertainty | self.weak_modal


def _find_column(columns: list[str], candidates: list[str]) -> str | None:
    lower = {c.lower(): c for c in columns}
    for cand in candidates:
        if cand in lower:
            return lower[cand]
    return None


def load_lm_dictionary(path: str | None = None) -> LMLexicon:
    """Carrega o Master Dictionary de um CSV local.

    `path` por padrao vem de H0_LM_DICTIONARY_PATH. Levanta FileNotFoundError
    com instrucoes se o caminho nao existir - propositalmente nao falha
    silenciosamente aqui como registry.py, porque sem o lexico
    score_filing() nao tem eixo de vagueza nenhum pra calcular, e um None
    silencioso ia mascarar isso.
    """
    path = path or os.environ.get(LM_DICTIONARY_PATH_ENV)
    if not path or not os.path.exists(path):
        raise FileNotFoundError(
            "Dicionario Loughran-McDonald nao encontrado. Baixe o CSV oficial "
            "(LoughranMcDonald_MasterDictionary_*.csv) em "
            "https://sraf.nd.edu/loughranmcdonald-master-dictionary/ , salve "
            "localmente (NAO commite no git - ver licenca no docstring deste "
            f"modulo) e aponte {LM_DICTIONARY_PATH_ENV} pro caminho, ou passe "
            "load_lm_dictionary(path=...) explicitamente."
        )

    df = pd.read_csv(path)
    columns = list(df.columns)
    word_col = _find_column(columns, ["word"])
    if not word_col:
        raise ValueError(
            f"CSV em {path} nao tem coluna 'Word' reconhecivel - colunas encontradas: {columns}"
        )

    def category_set(candidates: list[str]) -> frozenset[str]:
        col = _find_column(columns, candidates)
        if not col:
            return frozenset()
        member = pd.to_numeric(df[col], errors="coerce").fillna(0) > 0
        return frozenset(df.loc[member, word_col].astype(str).str.lower())

    kwargs = {name: category_set(cands) for name, cands in _CATEGORY_COLUMNS.items()}
    kwargs["weak_modal"] = category_set(_WEAK_MODAL_COLUMNS)
    kwargs["strong_modal"] = category_set(_STRONG_MODAL_COLUMNS)

    # Fallback: versoes do arquivo com uma unica coluna "Modal" (1=strong,
    # 2=moderate, 3=weak) em vez de colunas separadas por intensidade.
    if not kwargs["weak_modal"] and not kwargs["strong_modal"]:
        modal_col = _find_column(columns, ["modal"])
        if modal_col:
            modal_num = pd.to_numeric(df[modal_col], errors="coerce")
            kwargs["weak_modal"] = frozenset(
                df.loc[modal_num == 3, word_col].astype(str).str.lower()
            )
            kwargs["strong_modal"] = frozenset(
                df.loc[modal_num == 1, word_col].astype(str).str.lower()
            )

    lexicon = LMLexicon(**kwargs)
    if not lexicon.uncertainty and not lexicon.weak_modal:
        raise ValueError(
            f"CSV em {path} carregou mas nao achou nem 'Uncertainty' nem "
            "modais fracos - confira se e o Master Dictionary oficial e nao "
            "um subconjunto (score_filing precisa do eixo de vagueza)."
        )
    return lexicon
