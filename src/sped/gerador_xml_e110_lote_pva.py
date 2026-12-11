"""Conferencia assistida E110 em lote com base no TXT PVA.

A referencia PVA nao prova, por si so, o direito ao credito.
Exige aceite fiscal independente para credito CT-e, lote documental e
transferencia/saldo anterior. Sem isso NAO insere campos ou saldos.
"""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from decimal import Decimal, InvalidOperation

from src.sped.gerador_xml_apuracao import (
    CAMPOS_E110, ConfirmacoesICMSXML, conferir_apuracao_icms,
)
from src.sped.gerador_xml_bloco_e import CAMPOS_E110_SAIDA, montar_memoria_e110_rascunho
from src.sped.gerador_xml_referencia_pva import ReferenciaPVA


def _decimal(valor: object, descricao: str) -> Decimal:
    if valor is None or not str(valor).strip():
        raise ValueError(f"{descricao}: valor nao documentado no PVA")
    try:
        numero = Decimal(str(valor).strip().replace(",", "."))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{descricao}: valor invalido") from exc
    if not numero.is_finite() or numero < 0 or numero != numero.quantize(Decimal("0.01")):
        raise ValueError(f"{descricao}: valor negativo ou com mais de duas casas")
    return numero


def preparar_e110_lote_pva(
    referencia: ReferenciaPVA,
    confirmacoes: ConfirmacoesICMSXML,
    *,
    previa_corrigida: Mapping[str, object],
    referencia_apuracao: str,
    referencia_creditos: str,
    referencia_saldo_transferencia: str,
    revisao_fiscal_creditos_confirmada: bool = False,
    conciliacao_documentos_confirmada: bool = False,
    revisao_transferencia_confirmada: bool = False,
) -> tuple[ConfirmacoesICMSXML, dict[str, object]]:
    """Prepara copia das 11 declaracoes somente apos revisão documentada.

    Nao modifica os registros do TXT nem os XMLs; nao marca pagamento.
    """
    if not (revisao_fiscal_creditos_confirmada
            and conciliacao_documentos_confirmada
            and revisao_transferencia_confirmada):
        raise ValueError("Creditos, documentos e saldo/transferencias exigem tres aceites independentes")
    identidade = (referencia.cnpj, referencia.competencia, referencia.uf)
    if (
        (confirmacoes.cnpj_empresa, confirmacoes.competencia) != identidade[:2]
        or (
            previa_corrigida.get("cnpj"),
            previa_corrigida.get("competencia"),
            previa_corrigida.get("uf"),
        ) != identidade
    ):
        raise ValueError("CNPJ, competencia ou UF divergente")
    if referencia.alertas:
        raise ValueError("TXT PVA contem alertas; corrija antes do lote E110")
    if not referencia.e110 or not referencia.e110_campos:
        raise ValueError("E110 completo nao foi encontrado no TXT PVA")
    if set(referencia.e110_campos) != set(CAMPOS_E110_SAIDA):
        raise ValueError("TXT PVA nao contem todos os 14 campos do E110")
    refs = (referencia_apuracao, referencia_creditos, referencia_saldo_transferencia)
    if any(not isinstance(r, str) or not 8 <= len(r.strip()) <= 200
           or any(ord(c) < 32 or c == "|" for c in r) for r in refs):
        raise ValueError("Informe tres referencias documentais distintas com 8 a 200 caracteres")
    if len({r.strip() for r in refs}) != 3:
        raise ValueError("Documentacao de apuracao, credito e saldo nao pode ter a mesma referencia")

    valores = {campo: _decimal(referencia.e110_campos[campo], f"E110.{campo}")
               for campo in CAMPOS_E110_SAIDA}
    total_guias = sum(
        (_decimal(g.get("campos", {}).get("VL_OR", g.get("valor")), "E116.VL_OR")
         for g in referencia.e116),
        Decimal("0"),
    )
    if not referencia.e116 or total_guias != valores["VL_ICMS_RECOLHER"] + valores["DEB_ESP"]:
        raise ValueError("E116 de referencia nao concilia com E110 a recolher/debito especial")

    documentos = previa_corrigida.get("transportes_d100") or []
    if not isinstance(documentos, list) or not documentos:
        raise ValueError("Faltam os CT-e em memoria para validar a base documental")
    chaves = [str(item.get("chave") or (item.get("d100") or {}).get("CHV_CTE") or "")
              for item in documentos if isinstance(item, Mapping)]
    if len(chaves) != len(documentos) or len(set(chaves)) != len(chaves) or set(chaves) != set(referencia.chaves_d100):
        raise ValueError("Chaves dos CT-e da memoria nao coincidem com o TXT PVA")
    total_icms_cte = Decimal("0")
    for doc in documentos:
        chave = str(doc.get("chave") or (doc.get("d100") or {}).get("CHV_CTE") or "")
        if doc.get("tratamento_credito") == "SEM_CREDITO":
            raise ValueError(f"CT-e {chave}: declarado SEM_CREDITO, nao importar credito E110")
        grupos = doc.get("d190") or []
        if len(grupos) != 1 or len(referencia.d190_por_chave.get(chave, [])) != 1:
            raise ValueError(f"CT-e {chave}: D190 sem correspondencia unica no PVA")
        grupo_pva = referencia.d190_por_chave[chave][0]
        grupo = grupos[0]
        for campo in ("CST_ICMS", "CFOP", "ALIQ_ICMS", "VL_OPR", "VL_BC_ICMS", "VL_ICMS", "VL_RED_BC"):
            if campo in ("CST_ICMS", "CFOP"):
                igual = str(grupo.get(campo) or "") == str(grupo_pva.get(campo) or "")
            else:
                igual = _decimal(grupo.get(campo), f"D190.{campo}") == _decimal(
                    grupo_pva.get(campo), f"D190 PVA.{campo}"
                )
            if not igual:
                raise ValueError(f"CT-e {chave}: D190.{campo} diferente do PVA")
        total_icms_cte += _decimal(grupo["VL_ICMS"], f"CT-e {chave} ICMS")
    if total_icms_cte != valores["VL_TOT_CREDITOS"]:
        raise ValueError(
            f"ICMS D190 R$ {total_icms_cte:.2f} difere do credito E110 "
            f"R$ {valores['VL_TOT_CREDITOS']:.2f}; revisar outras origens"
        )

    previa_e110 = previa_corrigida.get("memoria_pre_apuracao_e110") or {}
    debitos_xml = previa_e110.get("total_icms_c190_saidas_xml")
    if debitos_xml is not None:
        if _decimal(debitos_xml, "Debitos C190 da previa") != valores["VL_TOT_DEBITOS"]:
            raise ValueError(
                "VL_TOT_DEBITOS PVA difere de C190 do lote: "
                "revisar ajustes e outras origens antes do registro em lote"
            )

    # Prova documental assinada pelo responsavel deve ter sido realmente
    # conferida; nenhuma referencia e criada automaticamente pelo sistema.
    nova = deepcopy(confirmacoes)
    usados = 0
    for campo in CAMPOS_E110:
        anterior = nova.campos_e110_documentados.get(campo)
        valor = f"{valores[campo]:.2f}"
        if anterior is not None:
            if anterior.get("valor") != valor:
                raise ValueError(f"E110.{campo} ja documentado com valor divergente")
            continue
        ref = (
            referencia_creditos
            if campo in {
                "VL_TOT_CREDITOS", "VL_AJ_CREDITOS", "VL_TOT_AJ_CREDITOS",
                "VL_ESTORNOS_DEB", "VL_ESTORNOS_CRED",
            } else referencia_saldo_transferencia
            if campo == "VL_SLD_CREDOR_ANT"
            else referencia_apuracao
        )
        nova.informar_campo_e110_documentado(campo, valor, ref.strip())
        usados += 1
    # Dois eventos independentes. Confirmar transferencia nao significa
    # presumir credito de NF-e de transferencia.
    if not nova.referencia_transferencia_revisada:
        nova.documentar_conciliacao_e110(
            "TRANSFERENCIA", referencia_saldo_transferencia.strip()
        )
    if not nova.referencia_documentos_conciliados:
        nova.documentar_conciliacao_e110("DOCUMENTOS", referencia_apuracao.strip())
    auditoria = conferir_apuracao_icms(
        nova.campos_e110_declarados(), nova.campos_e110_com_documentacao(),
        transferencia_credito_revisada=True, documentos_conciliados=True,
    )
    if auditoria.situacao != "MEMORIA_CONFERIDA":
        raise ValueError("E110 permanece incompleto; sem memoria conciliada")
    derivados = (
        ("VL_SLD_APURADO", auditoria.saldo_apurado),
        ("VL_ICMS_RECOLHER", auditoria.icms_a_recolher),
        ("VL_SLD_CREDOR_TRANSPORTAR", auditoria.saldo_credor_transportar),
    )
    for nome, derivado in derivados:
        if derivado is None or _decimal(derivado, nome) != valores[nome]:
            raise ValueError(f"{nome}: calculo E110 diverge do TXT PVA")
    memoria = montar_memoria_e110_rascunho(
        confirmacoes=nova.como_dict(),
        memoria_documental=previa_e110,
        cnpj=referencia.cnpj,
        competencia=referencia.competencia,
    )
    if memoria["situacao_calculo"] != "MEMORIA_CONFERIDA":
        raise ValueError("Memoria E110 ainda nao esta conciliada")
    return nova, {
        "campos_e110_documentados": len(nova.campos_e110_documentados),
        "campos_novos": usados,
        "icms_cte_conferido": f"{total_icms_cte:.2f}",
        "e110_recolher": f"{valores['VL_ICMS_RECOLHER']:.2f}",
        "credito_apropriado_automaticamente": False,
        "apto_transmitir": False,
    }
