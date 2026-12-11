"""Revisao E110 em lote sem depender de TXT corrigido do PVA.

A origem de cada valor e uma declaracao documental do periodo. Totais do
XML e ICMS de CT-e sao apenas referencias de conferencia, jamais creditos
ou saldos presumidos. A revisao parcial e aceita sem completar zeros.
"""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy

from src.sped.gerador_xml_apuracao import (
    CAMPOS_E110, ConfirmacoesICMSXML, conferir_apuracao_icms,
)
from src.sped.gerador_xml_bloco_e import montar_memoria_e110_rascunho

GRUPO_POR_CAMPO = {
    "VL_TOT_DEBITOS": "apuracao",
    "VL_AJ_DEBITOS": "apuracao",
    "VL_TOT_AJ_DEBITOS": "apuracao",
    "VL_ESTORNOS_CRED": "creditos",
    "VL_TOT_CREDITOS": "creditos",
    "VL_AJ_CREDITOS": "creditos",
    "VL_TOT_AJ_CREDITOS": "creditos",
    "VL_ESTORNOS_DEB": "apuracao",
    "VL_SLD_CREDOR_ANT": "saldo_anterior",
    "VL_TOT_DED": "apuracao",
    "DEB_ESP": "apuracao",
}


def calcular_proposta_debitos_xml(
    memoria: Mapping[str, object], *, cnpj: str, competencia: str,
) -> dict[str, object]:
    """Calcula debito documental sem presumir completude ou credito fiscal.

    Requer conciliacao C100/C190 de todas as NF-e de saida do lote.
    Retorna proposta para conferencia, NUNCA grava campo E110.
    """
    if not isinstance(memoria, Mapping) or (
        memoria.get("cnpj"), memoria.get("competencia")
    ) != (cnpj, competencia):
        raise ValueError("Memoria de debitos de outro CNPJ ou competencia")
    from decimal import Decimal, InvalidOperation
    quantidade = memoria.get("quantidade_nfes_saida_encontradas")
    conciliadas = memoria.get("quantidade_nfes_saida_conferidas")
    if (not isinstance(quantidade, int) or isinstance(quantidade, bool)
        or quantidade <= 0 or conciliadas != quantidade
        or memoria.get("conciliacao_c100_c190_sem_divergencias") is not True):
        raise ValueError("NF-e de saida ainda nao conciliadas integralmente no lote")
    candidato = memoria.get("icms_proprio_debito_candidato_lote")
    try:
        total = Decimal(str(candidato))
        c190 = Decimal(str(memoria.get("total_icms_c190_saidas_xml")))
        c100 = Decimal(str(memoria.get("total_icms_c100_saidas_xml")))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError("Total do ICMS das saidas nao esta calculado") from exc
    if (not all(v.is_finite() and v >= 0 and v == v.quantize(Decimal("0.01"))
                for v in (total, c100, c190))
        or total != c190 or total != c100):
        raise ValueError("Totais C100/C190 divergentes; nao propor debito E110")
    return {
        "campo": "VL_TOT_DEBITOS",
        "valor_documental": f"{total:.2f}",
        "nfes_conciliadas": quantidade,
        "fonte": "C100/C190 dos XMLs da competencia",
        "status": "PROPOSTA_NAO_CONFIRMADA",
        "exige_completude_ajustes_e_outros_documentos": True,
        "credito_cte_apropriado": False,
    }


def preparar_e110_lote_sem_pva(
    confirmacoes: ConfirmacoesICMSXML,
    *,
    previa_corrigida: Mapping[str, object],
    valores: Mapping[str, str],
    referencias: Mapping[str, str],
    conferencia_documental_confirmada: bool = False,
    transferencia_saldo_conferidos: bool = False,
    documentos_conciliados: bool = False,
) -> tuple[ConfirmacoesICMSXML, dict[str, object]]:
    """Salva em copia somente campos com valor e referencia, sem usar PVA.

    Declarar 0,00 exige o mesmo ato de confirmacao que qualquer outro valor.
    Saldos derivados so sao apurados quando 11 bases e as duas conciliacoes
    foram expressamente conferidas. Nada autoriza transmissao.
    """
    if conferencia_documental_confirmada is not True:
        raise ValueError("Confirme a revisao documental dos valores informados")
    if not isinstance(confirmacoes, ConfirmacoesICMSXML):
        raise ValueError("Confirmacoes E110 invalidas")
    if not isinstance(previa_corrigida, Mapping):
        raise ValueError("Previa corrigida invalida")
    if (previa_corrigida.get("cnpj"), previa_corrigida.get("competencia")) != (
        confirmacoes.cnpj_empresa, confirmacoes.competencia,
    ):
        raise ValueError("Previa E110 pertence a outro CNPJ ou competencia")
    if not isinstance(valores, Mapping) or not isinstance(referencias, Mapping):
        raise ValueError("Valores e referencias E110 devem ser informados")
    if set(valores) - set(CAMPOS_E110):
        raise ValueError("A revisao aceita somente os 11 campos base do E110")
    if set(referencias) - set(GRUPO_POR_CAMPO.values()):
        raise ValueError("Grupo de referencia documental E110 desconhecido")

    fonte = previa_corrigida.get("memoria_pre_apuracao_e110") or {}
    if fonte and (
        not isinstance(fonte, Mapping) or
        (fonte.get("cnpj"), fonte.get("competencia")) != (
            confirmacoes.cnpj_empresa, confirmacoes.competencia
        )
    ):
        raise ValueError("Memoria documental E110 de outro periodo ou estabelecimento")

    proposta = deepcopy(confirmacoes)
    novos = 0
    preservados = 0
    for campo in CAMPOS_E110:
        bruto = valores.get(campo)
        antigo = proposta.campos_e110_documentados.get(campo)
        if bruto is None or not str(bruto).strip():
            if antigo is not None:
                raise ValueError(
                    f"E110.{campo} ja documentado; use Retirar comprovacao "
                    "se precisar cancelar o valor"
                )
            continue
        valor = str(bruto).strip().replace(",", ".")
        if antigo is not None:
            # Mantem o campo e sua referencia originais intactos. Para
            # substituir comprovacao divergente ha remocao explicita na UI.
            verificador = deepcopy(confirmacoes)
            verificador.remover_campo_e110_documentado(campo)
            verificador.informar_campo_e110_documentado(
                campo, valor, antigo["referencia"],
            )
            if verificador.campos_e110_documentados[campo]["valor"] != antigo["valor"]:
                raise ValueError(
                    f"E110.{campo} ja possui valor diferente; retire "
                    "a comprovacao antiga antes de substituir"
                )
            preservados += 1
            continue
        grupo = GRUPO_POR_CAMPO[campo]
        proposta.informar_campo_e110_documentado(
            campo, valor, referencias.get(grupo, ""),
        )
        novos += 1

    if transferencia_saldo_conferidos and not proposta.referencia_transferencia_revisada:
        proposta.documentar_conciliacao_e110(
            "TRANSFERENCIA", referencias.get("saldo_anterior", ""),
        )
    if documentos_conciliados and not proposta.referencia_documentos_conciliados:
        proposta.documentar_conciliacao_e110(
            "DOCUMENTOS", referencias.get("apuracao", ""),
        )
    if not (novos or preservados or transferencia_saldo_conferidos or documentos_conciliados):
        raise ValueError("Nenhum valor ou conciliacao E110 foi informado")

    conferencia = conferir_apuracao_icms(
        proposta.campos_e110_declarados(),
        proposta.campos_e110_com_documentacao(),
        transferencia_credito_revisada=bool(proposta.referencia_transferencia_revisada),
        documentos_conciliados=bool(proposta.referencia_documentos_conciliados),
    )
    memoria = montar_memoria_e110_rascunho(
        confirmacoes=proposta.como_dict(),
        memoria_documental=fonte,
        cnpj=proposta.cnpj_empresa,
        competencia=proposta.competencia,
    )
    return proposta, {
        "campos_documentados": len(proposta.campos_e110_documentados),
        "campos_novos": novos,
        "campos_preservados": preservados,
        "campos_pendentes": list(conferencia.campos_pendentes),
        "conciliacao_transferencia": bool(proposta.referencia_transferencia_revisada),
        "conciliacao_documentos": bool(proposta.referencia_documentos_conciliados),
        "situacao_calculo": conferencia.situacao,
        "saldos_derivados": list(memoria.get("campos_derivados") or []),
        "credito_cte_apropriado_automaticamente": False,
        "apto_transmitir": False,
    }
