"""Memoria estrutural do Bloco 9 para rascunhos EFD nao transmissiveis.

Conta os registros efetivamente presentes, sem suprir blocos, apuracoes,
assinatura, PVA ou documentos faltantes. Os candidatos nao sao acrescentados
ao arquivo parcial como se fossem encerramentos oficiais.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
import re

_REGISTRO = re.compile(r"^[A-Z0-9]{4}$")


def memorizar_bloco_9(registros: Sequence[str]) -> dict[str, object]:
    """Calcula 9900, 9990 e 9999 apenas como memoria de conferencia."""
    if isinstance(registros, (str, bytes)):
        raise ValueError("Registros devem ser uma sequencia de linhas")
    tipos: Counter[str] = Counter()
    for numero, linha in enumerate(registros, start=1):
        if not isinstance(linha, str) or not linha.startswith("|") or not linha.endswith("|"):
            raise ValueError(f"Linha {numero}: formato de registro invalido")
        partes = linha.split("|")
        if len(partes) < 4 or not _REGISTRO.fullmatch(partes[1]):
            raise ValueError(f"Linha {numero}: REG invalido")
        reg = partes[1]
        if reg.startswith("9"):
            raise ValueError("Memoria exige somente blocos anteriores ao Bloco 9")
        tipos[reg] += 1

    # 9001 e 9990/9999 aparecem uma vez; o proprio 9900 tem
    # uma linha por tipo de registro, inclusive por ele mesmo.
    total_tipos = len(tipos) + 4
    contagem = dict(tipos)
    contagem.update({"9001": 1, "9900": total_tipos, "9990": 1, "9999": 1})
    linhas_9900 = [
        f"|9900|{reg}|{quantidade}|"
        for reg, quantidade in sorted(contagem.items())
    ]
    bloco_9 = ["|9001|0|", *linhas_9900, f"|9990|{total_tipos + 2}|"]
    qtd_total = len(registros) + len(bloco_9) + 1
    candidato = [*bloco_9, f"|9999|{qtd_total}|"]
    return {
        "tipo": "MEMORIA_BLOCO_9_NAO_HOMOLOGADA",
        "registros_anteriores": len(registros),
        "quantidades_por_registro": contagem,
        "linhas_9900": linhas_9900,
        "candidato_bloco_9": candidato,
        "quantidade_linhas_bloco_9": len(candidato),
        "quantidade_linhas_total_parcial": qtd_total,
        "apto_pva": False,
        "apto_transmitir": False,
    }
