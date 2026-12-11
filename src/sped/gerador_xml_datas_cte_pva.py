"""Concilia DT_A_P do D100 no TXT PVA com a emissao no XML do CT-e.

A data de emissao nao prova isoladamente a data da aquisicao/prestacao.
As sugestoes nao alteram XMLs, sessoes ou creditos; dependem de confirmacao
documental antes de serem registradas pelo usuario.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime
from typing import Any
import re

from src.sped.gerador_xml_referencia_pva import ReferenciaPVA


def preparar_datas_cte_pva(
    referencia: ReferenciaPVA,
    documentos: Iterable[object],
    *,
    cnpj: str,
    competencia: str,
    uf: str,
    datas_confirmadas: Mapping[str, str] | None = None,
) -> tuple[dict[str, str], dict[str, Any]]:
    """Candidatos {chave: DD/MM/AAAA} para aprovacao em lote.

    Exige todas as chaves do PVA, CT-e tomados/autorizados e datas de
    emissao iguais a DT_DOC e DT_A_P informadas no PVA. Quando DT_A_P e
    diferente de dhEmi, impede inferencia e requer conferencia individual.
    """
    if (referencia.cnpj, referencia.competencia, referencia.uf) != (
        cnpj, competencia, uf
    ):
        raise ValueError("PVA e XMLs pertencem a CNPJ, periodo ou UF diferentes")
    if referencia.alertas:
        raise ValueError("TXT PVA com alertas; revisar antes de conciliar datas")
    chaves_pva = referencia.chaves_d100
    if (
        not chaves_pva or len(set(chaves_pva)) != len(chaves_pva)
        or set(chaves_pva) != set(referencia.d100_por_chave)
    ):
        raise ValueError("Registros D100 do PVA incompletos ou duplicados")
    doc_ctes = [doc for doc in documentos if getattr(doc, "modelo", None) == "57"]
    if (
        len(doc_ctes) != len(chaves_pva)
        or {getattr(doc, "chave", "") for doc in doc_ctes} != set(chaves_pva)
    ):
        raise ValueError("Chaves dos CT-e XML diferentes do TXT do PVA")
    atuais = datas_confirmadas or {}
    propostas: dict[str, str] = {}
    mantidos: list[str] = []
    comparacao: list[dict[str, str]] = []
    for doc in sorted(doc_ctes, key=lambda item: getattr(item, "chave", "")):
        chave = doc.chave
        if (
            doc.direcao != "ENTRADA" or doc.situacao != "AUTORIZADA"
        ):
            raise ValueError(
                f"CT-e {chave}: situacao ou tomador nao autorizado para lote"
            )
        campos = referencia.d100_por_chave[chave]
        data_pva = str(campos.get("DT_A_P") or "").strip()
        data_doc_pva = str(campos.get("DT_DOC") or "").strip()
        if not re.fullmatch(r"\d{8}", data_pva):
            raise ValueError(f"CT-e {chave}: DT_A_P ausente ou invalida no PVA")
        if not re.fullmatch(r"\d{8}", data_doc_pva):
            raise ValueError(f"CT-e {chave}: DT_DOC ausente ou invalida no PVA")
        try:
            data_prestacao = datetime.strptime(data_pva, "%d%m%Y").date()
            data_doc = datetime.strptime(data_doc_pva, "%d%m%Y").date()
            data_xml = datetime.fromisoformat(str(doc.emissao)[:10]).date()
        except (ValueError, TypeError) as exc:
            raise ValueError(f"CT-e {chave}: data invalida no XML/PVA") from exc
        if data_doc != data_xml:
            raise ValueError(
                f"CT-e {chave}: DT_DOC do PVA diverge da emissao XML"
            )
        if data_prestacao != data_xml:
            raise ValueError(
                f"CT-e {chave}: DT_A_P diferente da emissao XML; "
                "confirmar data efetiva individualmente"
            )
        if data_prestacao.strftime("%m/%Y") != competencia:
            raise ValueError(f"CT-e {chave}: DT_A_P fora da competencia")
        data_formatada = data_prestacao.strftime("%d/%m/%Y")
        anterior = atuais.get(chave)
        data_do_documento = getattr(doc, "data_entrada_efetiva", "") or ""
        if anterior is not None and anterior != data_formatada:
            raise ValueError(
                f"CT-e {chave}: data ja confirmada difere da referencia PVA; "
                "nao sobrescrever"
            )
        if data_do_documento and data_do_documento != data_prestacao.isoformat():
            raise ValueError(
                f"CT-e {chave}: data efetiva da previa diverge do PVA"
            )
        if anterior is not None or data_do_documento:
            mantidos.append(chave)
        else:
            propostas[chave] = data_formatada
        comparacao.append({
            "chave": chave,
            "numero": str(getattr(doc, "numero", "") or ""),
            "dt_doc_xml": data_formatada,
            "dt_a_p_pva": data_formatada,
            "status": "JA_CONFIRMADA" if chave in mantidos else "PROPOSTA",
        })
    return propostas, {
        "ctes_conciliados": len(comparacao),
        "datas_novas": len(propostas),
        "datas_preservadas": len(mantidos),
        "detalhes": comparacao,
        "credito_e110_alterado": False,
        "apto_transmitir": False,
    }
