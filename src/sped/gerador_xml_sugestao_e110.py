"""Sugestoes nao homologadas para preenchimento manual do E110.

Retorna valor candidato somente quando o lote NF-e e os totais C100/C190
se reconciliam. Nunca registra declaracao, referencia fiscal ou credito.
"""
from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation


def sugerir_debito_icms_saida_lote(
    memoria: Mapping[str, object] | None,
    campo: str,
) -> str | None:
    """Sugere VL_TOT_DEBITOS, sem considerar o lote como mes completo."""
    if campo != "VL_TOT_DEBITOS" or not isinstance(memoria, Mapping):
        return None
    if memoria.get("conciliacao_c100_c190_sem_divergencias") is not True:
        return None
    try:
        encontrados = int(memoria["quantidade_nfes_saida_encontradas"])
        conferidos = int(memoria["quantidade_nfes_saida_conferidas"])
    except (KeyError, ValueError, TypeError):
        return None
    if encontrados <= 0 or encontrados != conferidos:
        return None

    fontes = (
        "icms_proprio_debito_candidato_lote",
        "total_icms_c100_saidas_xml",
        "total_icms_c190_saidas_xml",
    )
    valores: list[Decimal] = []
    for chave in fontes:
        try:
            raw = memoria[chave]
            if raw is None or isinstance(raw, bool):
                return None
            decimal = Decimal(str(raw))
            if not decimal.is_finite() or decimal < 0 or decimal != decimal.quantize(Decimal("0.01")):
                return None
            valores.append(decimal)
        except (KeyError, InvalidOperation, ValueError, TypeError):
            return None
    if len(set(valores)) != 1:
        return None
    return f"{valores[0]:.2f}"
