"""
Universo de tickers negociáveis nos EUA, com metadados.

Carrega NASDAQ + NYSE + AMEX e normaliza market cap para float.
O market cap serve para o filtro de obscuridade: a literatura mostra que o
efeito preditivo de discussao online e mais forte em small caps.
"""

import json
import os
from dataclasses import dataclass
from functools import lru_cache

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
EXCHANGES = ("nasdaq", "nyse", "amex")


@dataclass(frozen=True)
class Security:
    symbol: str
    name: str
    market_cap: float  # em USD; 0.0 quando desconhecido
    sector: str
    exchange: str

    @property
    def is_small_cap(self) -> bool:
        """Abaixo de 10B. Zero = desconhecido, tratado como nao-qualificado."""
        return 0 < self.market_cap < 10_000_000_000


def _parse_cap(raw: str) -> float:
    if not raw:
        return 0.0
    try:
        return float(str(raw).replace("$", "").replace(",", "").strip())
    except ValueError:
        return 0.0


@lru_cache(maxsize=1)
def load_universe() -> dict[str, Security]:
    universe: dict[str, Security] = {}
    for ex in EXCHANGES:
        path = os.path.join(DATA_DIR, f"{ex}.json")
        if not os.path.exists(path):
            continue
        with open(path) as fh:
            for row in json.load(fh):
                sym = row.get("symbol", "").strip().upper()
                if not sym or sym in universe:
                    continue
                universe[sym] = Security(
                    symbol=sym,
                    name=row.get("name", "").strip(),
                    market_cap=_parse_cap(row.get("marketCap", "")),
                    sector=row.get("sector", "").strip(),
                    exchange=ex.upper(),
                )
    if not universe:
        raise RuntimeError(
            f"Nenhum arquivo de simbolos encontrado em {DATA_DIR}. "
            "Rode scripts/fetch_universe.sh primeiro."
        )
    return universe


@lru_cache(maxsize=1)
def valid_symbols() -> frozenset[str]:
    return frozenset(load_universe().keys())


def lookup(symbol: str) -> Security | None:
    return load_universe().get(symbol.upper())
