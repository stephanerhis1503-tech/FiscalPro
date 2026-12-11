"""Sugestao de datas para D100 dos CT-e, extraidas da emissao no XML.

DT_DOC/dhEmi nao prova, isoladamente, DT_A_P (aquisicao/prestacao). Este
modulo apenas prepara candidatos para confirmacao expressa do usuario,
sem persistir/alterar os documentos e sem gerar SPED TXT.
"""
from __future__ import annotations

from datetime import datetime
from typing import Iterable, Mapping
import re

from src.sped.gerador_xml_inventario import DocumentoXML


def sugerir_datas_cte_emissao(
    documentos: Iterable[DocumentoXML],
    competencia: str,
    datas_confirmadas: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Candidatos {chave: DD/MM/AAAA} para confirmacao em lote.

    Apenas CT-e modelo 57 tomados, autorizados, sem data confirmada,
    emitidos dentro da competencia. Nao presume realizacao do servico.
    """
    if not re.fullmatch(r"(0[1-9]|1[0-2])/\d{4}", competencia):
        raise ValueError("Competencia no formato MM/AAAA")
    confirmadas = datas_confirmadas or {}
    sugestoes: dict[str, str] = {}
    for doc in documentos:
        if (doc.modelo != "57" or doc.direcao != "ENTRADA"
                or doc.situacao != "AUTORIZADA"
                or doc.chave in confirmadas
                or doc.data_entrada_efetiva):
            continue
        try:
            emissao = datetime.strptime(doc.emissao[:10], "%Y-%m-%d")
        except (ValueError, TypeError):
            continue
        if emissao.strftime("%m/%Y") != competencia:
            continue
        sugestoes[doc.chave] = emissao.strftime("%d/%m/%Y")
    return sugestoes
