"""Sugestoes de datas de NF-e de entrada por CFOP e dia de emissao.

Nenhuma data sugerida prova entrada real; o usuario precisa conferir
comprovantes do lote ANTES de registrar qualquer DT_E_S. Somente leitura.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Iterable, Mapping
import re

from src.sped.gerador_xml_inventario import DocumentoXML


def agrupar_datas_nfe_entrada_emissao(
    documentos: Iterable[DocumentoXML],
    competencia: str,
    datas_confirmadas: Mapping[str, str] | None = None,
) -> dict[tuple[str, str], dict[str, str]]:
    """Agrupa { (CFOP, DD/MM/AAAA): {chave: data} } para revisao expressa.

    Seleciona apenas NF-e autorizada, de entrada, emitida na competencia,
    sem data confirmada, com um unico CFOP. Nao modifica os documentos.
    """
    if not re.fullmatch(r"(0[1-9]|1[0-2])/20\d{2}", competencia):
        raise ValueError("Competencia no formato MM/AAAA")
    ja_confirmadas = datas_confirmadas or {}
    grupos: dict[tuple[str, str], dict[str, str]] = defaultdict(dict)
    for doc in documentos:
        if (
            doc.modelo != "55"
            or doc.direcao != "ENTRADA"
            or doc.situacao != "AUTORIZADA"
            or doc.chave in ja_confirmadas
            or doc.data_entrada_efetiva
        ):
            continue
        cfops = {str(x).strip() for x in doc.cfops_documento if str(x).strip()}
        if len(cfops) != 1:
            continue
        cfop = next(iter(cfops))
        if not re.fullmatch(r"[12]\d{3}", cfop):
            continue
        try:
            emissao = datetime.strptime(doc.emissao[:10], "%Y-%m-%d")
        except (TypeError, ValueError):
            continue
        if emissao.strftime("%m/%Y") != competencia:
            continue
        data = emissao.strftime("%d/%m/%Y")
        grupos[(cfop, data)][doc.chave] = data
    return {grupo: chaves for grupo, chaves in sorted(grupos.items())}
