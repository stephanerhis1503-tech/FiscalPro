"""Proposta documentada de D100/D190 para CT-e SEM CREDITO.

Nao usar o destaque de ICMS do XML como credito do tomador.
O CST 090 sob enfoque do declarante depende de confirmacao fiscal
expressa; esta funcao nunca muda a classificacao SEM_CREDITO,
nem preenche E110. A reducao de base de calculo so e preenchida com 0,00 se
  documentalmente inexistente; evita campo obrigatorio vazio no PVA.
"""
from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
import re

from .gerador_xml_correcoes_cde import criar_correcao_cde


def _valor(valor: object, origem: str) -> Decimal:
    if valor is None or isinstance(valor, bool) or not str(valor).strip():
        raise ValueError(f"{origem}: valor nao informado")
    try:
        n = Decimal(str(valor).strip().replace(",", "."))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{origem}: valor invalido") from exc
    if not n.is_finite() or n < 0 or n != n.quantize(Decimal("0.01")):
        raise ValueError(f"{origem}: valor monetario invalido")
    return n


def preparar_correcao_d190_sem_credito_lote(
    previa: Mapping[str, object], *,
    referencia: str,
    justificativa: str,
    cst_fiscal_confirmado: str,
    correcoes_existentes: list[Mapping[str, object]] | None = None,
) -> tuple[list[dict[str, object]], dict[str, object]]:
    """Cinco campos de D100/D190 por CT-e; nao contabiliza credito fiscal.

    Serve para CT-e tributado na emissao, mas SEM DIREITO A CREDITO na
    entrada conforme confirmacao fiscal: CST declarado 090, BC e ICMS
    escrituraveis 0,00, reducao de base comprovadamente zero.
    O ICMS do XML continua visivel e intacto na memoria de auditoria.
    """
    if cst_fiscal_confirmado != "090":
        raise ValueError(
            "Este lote simplificado exige confirmar CST 090 sob a otica "
            "do tomador; outras situacoes devem ser revisadas individualmente"
        )
    documentos = previa.get("transportes_d100") or []
    if not isinstance(documentos, list):
        raise ValueError("CT-e: lista de documentos invalida")
    existentes: dict[tuple[str, str, int, str], str] = {}
    for item in correcoes_existentes or []:
        if not isinstance(item, Mapping):
            raise ValueError("Correcao anterior malformada")
        k = (
            str(item.get("registro") or ""),
            str(item.get("chave") or ""),
            int(item.get("indice") or 0),
            str(item.get("campo") or ""),
        )
        v = str(item.get("valor_corrigido") or "")
        if k in existentes and existentes[k] != v:
            raise ValueError("Correcao anterior conflitante")
        existentes[k] = v
    propostas: list[dict[str, object]] = []
    resumo_documentos: list[dict[str, str]] = []
    total_icms_xml = Decimal("0")
    for entrada in documentos:
        if not isinstance(entrada, Mapping):
            raise ValueError("CT-e: documento invalido")
        if entrada.get("tratamento_credito") != "SEM_CREDITO":
            continue
        chave = str(entrada.get("chave") or "")
        d100 = entrada.get("d100") or {}
        grupos = entrada.get("d190") or []
        if (not re.fullmatch(r"\d{44}", chave)
                or not isinstance(d100, Mapping)
                or d100.get("CHV_CTE") != chave
                or d100.get("IND_OPER") != "0"
                or d100.get("COD_SIT") != "00"
                or not isinstance(grupos, list) or len(grupos) != 1
                or not isinstance(grupos[0], Mapping)):
            raise ValueError(
                f"CT-e {chave[-10:]}: revisar emissao, situacao, entrada e grupo D190"
            )
        d190 = grupos[0]
        if d190.get("CST_ORIGINAL_XML") != "00":
            raise ValueError(
                f"CT-e {d100.get('NUM_DOC')}: CST do XML nao e 00; revisar"
            )
        if not re.fullmatch(r"[123]\d{3}", str(d190.get("CFOP") or "")):
            raise ValueError(f"CT-e {d100.get('NUM_DOC')}: CFOP de entrada nao validado")
        if (d190.get("BASE_ICMS_XML_INFORMADA") is not True
                or d190.get("ICMS_XML_INFORMADO") is not True):
            raise ValueError(
                f"CT-e {d100.get('NUM_DOC')}: XML sem base e/ou ICMS declarado"
            )
        valor_doc = _valor(d100.get("VL_DOC"), "D100.VL_DOC")
        valor_oper = _valor(d190.get("VL_OPR"), "D190.VL_OPR")
        base_xml = _valor(d190.get("BASE_ICMS_XML"), "ICMS base no XML")
        imposto_xml = _valor(d190.get("ICMS_DESTACADO_XML"), "ICMS no XML")
        if valor_doc <= 0 or valor_doc != valor_oper or base_xml != valor_oper or imposto_xml <= 0:
            raise ValueError(
                f"CT-e {d100.get('NUM_DOC')}: documentos nao sustentam este lote"
            )
        red = str(d190.get("REDUCAO_BC_XML") or "").strip()
        if red and _valor(red, "Reducao BC XML") != Decimal("0"):
            raise ValueError(
                f"CT-e {d100.get('NUM_DOC')}: reducao de BC no XML; revisar"
            )
        campos = (
            ("D190", "CST_ICMS", "090", d190),
            ("D190", "VL_BC_ICMS", "0.00", d190),
            ("D190", "VL_ICMS", "0.00", d190),
            ("D190", "VL_RED_BC", "0.00", d190),
            ("D100", "VL_BC_ICMS", "0.00", d100),
            ("D100", "VL_ICMS", "0.00", d100),
        )
        novos = 0
        for registro, campo, valor, origem in campos:
            ident = (registro, chave, 0, campo)
            if ident in existentes:
                if existentes[ident] != valor:
                    raise ValueError(
                        f"CT-e {d100.get('NUM_DOC')}: correcao {registro}.{campo} ja "
                        "documentada com valor divergente; nao substituir"
                    )
                continue
            atual = str(origem.get(campo) or "").strip()
            if atual and not atual.startswith(("REVISAR", "PENDENTE")) and atual != valor:
                raise ValueError(
                    f"CT-e {d100.get('NUM_DOC')}: {registro}.{campo} ja possui "
                    "valor diferente; nao substituir"
                )
            if atual == valor:
                continue
            propostas.append(
                criar_correcao_cde(
                    previa, registro=registro, chave=chave, indice=0,
                    campo=campo, valor=valor,
                    referencia=referencia, justificativa=justificativa,
                )
            )
            novos += 1
        if novos:
            total_icms_xml += imposto_xml
            resumo_documentos.append({
                "numero": str(d100.get("NUM_DOC") or ""),
                "chave": chave,
                "cfop": str(d190.get("CFOP") or ""),
                "icms_destacado_xml": f"{imposto_xml:.2f}",
                "correcoes": str(novos),
            })
    if not propostas:
        raise ValueError("Nenhum D190 SEM CREDITO pendente para este lote")
    return propostas, {
        "quantidade_cte": len(resumo_documentos),
        "quantidade_campos": len(propostas),
        "icms_destacado_xml_sem_credito": f"{total_icms_xml:.2f}",
        "cst_fiscal_confirmado": cst_fiscal_confirmado,
        "documentos": resumo_documentos,
        "apropriacao_credito_e110": False,
        "altera_xml": False,
        "altera_e110": False,
    }
