"""Exportacao experimental dos registros ja inventariados da EFD ICMS/IPI.

Saida deliberadamente NAO IMPORTAVEL NO PVA: prefixo de alerta, bloco E
parcial, ausencia dos blocos restantes e encerramentos gerais.
Nao inventa dados, creditos, datas, saldos nem valores do E110.
E um artefato de revisao campo a campo, nao uma EFD transmissivel.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict
from decimal import Decimal, InvalidOperation
from pathlib import Path

from src.sped.gerador_xml_integridade import conferir_integridade_documental
from src.sped.gerador_xml_bloco9_memoria import memorizar_bloco_9
from src.sped.gerador_xml_estrutura_efd import diagnosticar_estrutura_efd
from src.sped.gerador_xml_blocos_estrutura import montar_blocos_auxiliares_candidatos
from src.sped.gerador_xml_e111_e116 import preparar_e111_e116
from src.sped.gerador_xml_apuracao import obter_cod_fin_efd_confirmado
from src.sped.gerador_xml_cancelamento_cte import aplicar_cancelamentos_cte
from src.sped.gerador_xml_bloco_e import (
    CAMPOS_E110_SAIDA, montar_memoria_e110_rascunho,
)
import calendar
import re


_C100 = (
    "IND_OPER IND_EMIT COD_PART COD_MOD COD_SIT SER NUM_DOC CHV_NFE "
    "DT_DOC DT_E_S VL_DOC IND_PGTO VL_DESC VL_ABAT_NT VL_MERC IND_FRT "
    "VL_FRT VL_SEG VL_OUT_DA VL_BC_ICMS VL_ICMS VL_BC_ICMS_ST VL_ICMS_ST "
    "VL_IPI VL_PIS VL_COFINS VL_PIS_ST VL_COFINS_ST"
).split()
_C101 = "VL_FCP_UF_DEST VL_ICMS_UF_DEST VL_ICMS_UF_REM".split()
_C170 = (
    "NUM_ITEM COD_ITEM DESCR_COMPL QTD UNID VL_ITEM VL_DESC IND_MOV "
    "CST_ICMS CFOP COD_NAT VL_BC_ICMS ALIQ_ICMS VL_ICMS VL_BC_ICMS_ST "
    "ALIQ_ST VL_ICMS_ST IND_APUR CST_IPI COD_ENQ VL_BC_IPI ALIQ_IPI "
    "VL_IPI CST_PIS VL_BC_PIS ALIQ_PIS_QUANT QUANT_BC_PIS ALIQ_PIS "
    "VL_PIS CST_COFINS VL_BC_COFINS ALIQ_COFINS_QUANT QUANT_BC_COFINS "
    "ALIQ_COFINS VL_COFINS COD_CTA VL_ABAT_NT"
).split()
_C190 = (
    "CST_ICMS CFOP ALIQ_ICMS VL_OPR VL_BC_ICMS VL_ICMS VL_BC_ICMS_ST "
    "VL_ICMS_ST VL_RED_BC VL_IPI COD_OBS"
).split()
_D100 = (
    "IND_OPER IND_EMIT COD_PART COD_MOD COD_SIT SER SUB NUM_DOC CHV_CTE "
    "DT_DOC DT_A_P TP_CTE CHV_CTE_REF VL_DOC VL_DESC IND_FRT VL_SERV "
    "VL_BC_ICMS VL_ICMS VL_NT COD_INF COD_CTA COD_MUN_ORIG COD_MUN_DEST"
).split()
_D190 = (
    "CST_ICMS CFOP ALIQ_ICMS VL_OPR VL_BC_ICMS VL_ICMS VL_RED_BC COD_OBS"
).split()
_0150 = "COD_PART NOME COD_PAIS CNPJ CPF IE COD_MUN SUFRAMA END NUM COMPL BAIRRO".split()
_0200 = (
    "COD_ITEM DESCR_ITEM COD_BARRA COD_ANT_ITEM UNID_INV TIPO_ITEM "
    "COD_NCM EX_IPI COD_GEN COD_LST ALIQ_ICMS CEST"
).split()
_0100 = "NOME CPF CRC CNPJ CEP END NUM COMPL BAIRRO FONE FAX EMAIL COD_MUN".split()
_0005 = "FANTASIA CEP END NUM COMPL BAIRRO FONE FAX EMAIL".split()

_DECIMAL_FIELDS = frozenset(
    {
        "VL_DOC", "VL_DESC", "VL_ABAT_NT", "VL_MERC", "VL_FRT", "VL_SEG",
        "VL_OUT_DA", "VL_BC_ICMS", "VL_ICMS", "VL_BC_ICMS_ST",
        "VL_ICMS_ST", "VL_IPI", "VL_PIS", "VL_COFINS", "VL_PIS_ST",
        "VL_COFINS_ST", "VL_ITEM", "VL_OPR", "VL_RED_BC", "VL_SERV",
        "VL_NT", "VL_BC_IPI", "VL_BC_PIS", "VL_BC_COFINS",
        "VL_FCP_UF_DEST", "VL_ICMS_UF_DEST", "VL_ICMS_UF_REM",
        "VL_AJ_APUR", "VL_OR",
    }
)
_QTD_FIELDS = {"QTD", "QUANT_BC_PIS", "QUANT_BC_COFINS"}
_ALIQUOTA_FIELDS = {"ALIQ_ICMS", "ALIQ_ST", "ALIQ_IPI", "ALIQ_PIS", "ALIQ_COFINS", "ALIQ_PIS_QUANT", "ALIQ_COFINS_QUANT"}
_PIS_COFINS_C100 = frozenset({"VL_PIS", "VL_COFINS", "VL_PIS_ST", "VL_COFINS_ST"})
_PIS_COFINS_C170 = frozenset({
    "CST_PIS", "VL_BC_PIS", "ALIQ_PIS_QUANT", "QUANT_BC_PIS",
    "ALIQ_PIS", "VL_PIS", "CST_COFINS", "VL_BC_COFINS",
    "ALIQ_COFINS_QUANT", "QUANT_BC_COFINS", "ALIQ_COFINS", "VL_COFINS",
})



def _dados(preview) -> Mapping[str, object]:
    if isinstance(preview, Mapping):
        return preview
    return {
        "tipo": "PREVIA_NAO_TRANSMITIR",
        "cnpj": preview.cnpj,
        "competencia": preview.competencia,
        "uf": preview.uf,
        "apto_gerar_txt": preview.apto_gerar_txt,
        "participantes_0150": preview.participantes_0150,
        "unidades_0190": preview.unidades_0190,
        "produtos_0200": preview.produtos_0200,
        "documentos": [asdict(x) for x in preview.documentos],
        "transportes_d100": [asdict(x) for x in preview.transportes_d100],
        "triagem_creditos_cte": getattr(preview, "triagem_creditos_cte", []),
        "resumo_creditos_cte": getattr(preview, "resumo_creditos_cte", {}),
        "cancelamentos_cte_documentados": getattr(preview, "cancelamentos_cte_documentados", {}),
        # O resumo e a conciliacao C/D tambem alimentam a triagem. Nao
        # descartar estes campos ao converter uma PreviaSpedXML em dicionario:
        # isso fazia o relatorio mostrar 0 NF-e/CT-e pendentes indevidamente.
        "resumo": preview.resumo,
        "conciliacao_cte": preview.conciliacao_cte,
        "cadastro_preliminar": preview.cadastro_preliminar,
        "diagnostico_fechamento": preview.diagnostico_fechamento,
        "confirmacoes_apuracao": preview.confirmacoes_apuracao,
        "confirmacoes_bloco_e": preview.confirmacoes_bloco_e,
        "confirmacoes_difal_por_uf": preview.confirmacoes_difal_por_uf,
        "confirmacoes_aplicabilidade": preview.confirmacoes_aplicabilidade,
        "correcoes_cde_documentadas": preview.correcoes_cde_documentadas,
        "memoria_pre_apuracao_e110": preview.memoria_pre_apuracao_e110,
        "triagem_difal_nfe": preview.triagem_difal_nfe,
        "resumo_difal_nfe": preview.resumo_difal_nfe,
    }


def _valor(valor: object, campo: str, alertas: set[str]) -> str:
    if valor is None or valor == "":
        return ""
    raw = str(valor).strip()
    if raw.upper().startswith(("REVISAR", "NAO_CLASSIFICADO")):
        alertas.add(f"Campo {campo} ainda nao confirmado; exportado em branco")
        return ""
    if any(c in raw for c in ("|", "\r", "\n", "\x00")):
        raise ValueError(f"Caracter proibido em {campo}")
    if campo in _DECIMAL_FIELDS or campo in _QTD_FIELDS or campo in _ALIQUOTA_FIELDS or campo in CAMPOS_E110_SAIDA:
        try:
            d = Decimal(raw.replace(",", "."))
        except (InvalidOperation, ValueError) as exc:
            raise ValueError(f"Campo {campo} numerico invalido: {raw!r}") from exc
        if not d.is_finite() or d < 0:
            raise ValueError(f"Campo {campo} numerico invalido")
        if campo in _DECIMAL_FIELDS or campo in CAMPOS_E110_SAIDA:
            if d != d.quantize(Decimal("0.01")):
                raise ValueError(f"Campo {campo}: mais de duas casas decimais")
            return format(d, ".2f").replace(".", ",")
        return format(d, "f").replace(".", ",")
    return raw


def _linha(reg: str, fonte: Mapping[str, object] | None,
           campos: list[str], alertas: set[str]) -> str:
    dados = fonte or {}
    if not isinstance(dados, Mapping):
        raise ValueError(f"Registro {reg} nao contem objeto")
    # EFD-ICMS/IPI: manter campos PIS/COFINS vazios sem alterar
    # os valores capturados dos XMLs na previa usada para auditoria.
    if reg == "C100":
        campos_sem_informar = _PIS_COFINS_C100
    elif reg == "C170":
        campos_sem_informar = _PIS_COFINS_C170
    else:
        campos_sem_informar = frozenset()
    valores = [
        "" if c in campos_sem_informar else _valor(dados.get(c), c, alertas)
        for c in campos
    ]
    return "|" + "|".join([reg, *valores]) + "|"


def _data_periodo(competencia: str) -> tuple[str, str]:
    match = re.fullmatch(r"(0[1-9]|1[0-2])/(20\d{2})", competencia)
    if not match:
        raise ValueError("Competencia precisa ser MM/AAAA")
    mes, ano = int(match[1]), int(match[2])
    return f"01{mes:02d}{ano:04d}", f"{calendar.monthrange(ano, mes)[1]:02d}{mes:02d}{ano:04d}"



def diagnosticar_campos_txt_rascunho(preview) -> dict[str, object]:
    """Lista lacunas reais dos registros basicos sem converter vazios em zero.

    Apenas alertas tecnico-estruturais sobre o rascunho, nao validacao PVA.
    Campos D190 de escrituracao podem depender do enquadramento fiscal
    do tomador; a ausencia e um bloqueio, nunca autorizacao para supor 0.
    """
    p = _dados(preview)
    if p.get("cancelamentos_cte_documentados"):
        p, _ = aplicar_cancelamentos_cte(p)
    documentos = p.get("documentos") or []
    transportes = p.get("transportes_d100") or []
    faltantes: dict[str, int] = {}
    detalhes_analiticos: list[dict[str, str]] = []
    codigo_efd = p.get("cadastro_preliminar") or {}
    if not isinstance(codigo_efd, Mapping):
        codigo_efd = {}
    if not codigo_efd.get("cadastro_efd"):
        faltantes["0000.CADASTRO_EFD"] = 1
    # Confirmacao explicita por estabelecimento e competencia.
    if not obter_cod_fin_efd_confirmado(
        p.get("confirmacoes_apuracao"), cnpj=str(p.get("cnpj", "")),
        competencia=str(p.get("competencia", "")),
    ):
        faltantes["0000.COD_FIN"] = 1
    memoria = montar_memoria_e110_rascunho(
        confirmacoes=p.get("confirmacoes_apuracao"),
        memoria_documental=p.get("memoria_pre_apuracao_e110"),
        cnpj=str(p.get("cnpj", "")), competencia=str(p.get("competencia", "")),
    )
    for campo in memoria["campos_pendentes"]:
        faltantes[f"E110.{campo}"] = 1
    # Campos requeridos pelo PVA vistos no primeiro teste real de 11/2026.
    # Apenas diagnosticar: XML NF-e pode nao conter endereco ou indicador
    # EFD de pagamento/frete confirmado. Jamais preencher dados ficticios.
    for participante in p.get("participantes_0150") or []:
        if not isinstance(participante, Mapping):
            continue
        for campo in ("END",):
            valor = participante.get(campo)
            if valor is None or not str(valor).strip() or str(valor).startswith("REVISAR"):
                nome = f"0150.{campo}"
                faltantes[nome] = faltantes.get(nome, 0) + 1
    for documento in documentos:
        c100 = documento.get("c100") or {}
        if c100.get("COD_SIT") == "02":
            continue
        for campo in ("IND_PGTO", "IND_FRT"):
            valor = c100.get(campo)
            if valor is None or not str(valor).strip() or str(valor).startswith("REVISAR"):
                nome = f"C100.{campo}"
                faltantes[nome] = faltantes.get(nome, 0) + 1
                detalhes_analiticos.append({
                    "registro": "C100", "chave_documento": str(documento.get("chave", "")),
                    "campo": campo, "motivo": "OBRIGATORIO_PVA_NAO_INFORMADO",
                })
    for transporte in transportes:
        if not isinstance(transporte, Mapping):
            continue
        d100 = transporte.get("d100") or {}
        if d100.get("COD_SIT") in {"02", "03"}:
            continue
        valor = d100.get("IND_FRT")
        if valor is None or not str(valor).strip() or str(valor).startswith("REVISAR"):
            nome = "D100.IND_FRT"
            faltantes[nome] = faltantes.get(nome, 0) + 1
            detalhes_analiticos.append({
                "registro": "D100", "chave_documento": str(transporte.get("chave", "")),
                "campo": "IND_FRT", "motivo": "OBRIGATORIO_PVA_NAO_INFORMADO",
            })
    d190_criticos = ("CST_ICMS", "VL_OPR", "VL_BC_ICMS", "VL_ICMS", "VL_RED_BC")
    for documento in documentos:
        for analitico in documento.get("c190") or []:
            valor = analitico.get("VL_RED_BC")
            if valor is None or not str(valor).strip() or str(valor).startswith("REVISAR"):
                nome = "C190.VL_RED_BC"
                faltantes[nome] = faltantes.get(nome, 0) + 1
                detalhes_analiticos.append({
                    "registro": "C190", "chave_documento": str(documento.get("chave", "")),
                    "campo": "VL_RED_BC", "cst_icms": str(analitico.get("CST_ICMS") or ""),
                    "cfop": str(analitico.get("CFOP") or ""),
                    "motivo": "NAO_INFORMADO_OU_EM_REVISAO",
                })
    for transporte in transportes:
        if not isinstance(transporte, Mapping):
            raise ValueError("CT-e malformado na previa")
        d100 = transporte.get("d100") or {}
        if d100.get("COD_SIT") in {"02", "03"}:
            continue
        for chave in ("TP_CTE", "COD_MUN_ORIG", "COD_MUN_DEST"):
            if not str(d100.get(chave) or "").strip():
                nome = f"D100.{chave}"
                faltantes[nome] = faltantes.get(nome, 0) + 1
        for analitico in transporte.get("d190") or []:
            for chave in d190_criticos:
                # PVA 12/2026: CST_ICMS, VL_BC_ICMS, VL_ICMS e
                # VL_RED_BC vazios foram apontados como obrigatorios nos
                # cinco D190 de CT-e marcados SEM_CREDITO (20 erros).
                # Isto e somente diagnostico: NAO copiar valores do
                # XML, atribuir CST ou presumir 0,00. A escrituracao
                # sera decidida com documentacao e validacao no PVA.
                valor = analitico.get(chave)
                if valor is None or not str(valor).strip() or str(valor).startswith("REVISAR"):
                    nome = f"D190.{chave}"
                    faltantes[nome] = faltantes.get(nome, 0) + 1
                    detalhes_analiticos.append({
                        "registro": "D190", "chave_documento": str(transporte.get("chave", "")),
                        "campo": chave, "cst_icms": str(analitico.get("CST_ICMS") or ""),
                        "cfop": str(analitico.get("CFOP") or ""),
                        "motivo": "NAO_INFORMADO_OU_EM_REVISAO",
                        # Valores do prestador sao evidencia, nao credito
                        # automaticamente apropriavel pelo tomador.
                        "cst_xml": str(analitico.get("CST_ORIGINAL_XML") or ""),
                        "cst_efd_candidato": str(analitico.get("CST_EFD_CANDIDATO") or ""),
                        "base_xml": str(analitico.get("BASE_ICMS_XML") or ""),
                        "icms_xml": str(analitico.get("ICMS_DESTACADO_XML") or ""),
                        "base_xml_informada": bool(analitico.get("BASE_ICMS_XML_INFORMADA")),
                        "icms_xml_informado": bool(analitico.get("ICMS_XML_INFORMADO")),
                        "reducao_bc_xml": str(analitico.get("REDUCAO_BC_XML") or ""),
                        "conferencia_calculo_xml": str(analitico.get("CONFERENCIA_CALCULO_XML") or ""),
                    })
    return {
        "tipo": "DIAGNOSTICO_PRE_PVA_NAO_HOMOLOGADO",
        "documentos_c100": len(documentos),
        "documentos_d100": len(transportes),
        "campos_a_conferir": dict(sorted(faltantes.items())),
        "detalhes_analiticos": detalhes_analiticos,
        "pendencia_e110": True,
        "pendencia_encerramentos": True,
        "apto_pva": False,
    }


def montar_rascunho_txt(preview) -> str:
    """Gera TXT de auditoria 0000/0,C,D: impossivel confundir com EFD assinavel."""
    p = _dados(preview)
    if p.get("cancelamentos_cte_documentados"):
        p, _ = aplicar_cancelamentos_cte(p)
    if p.get("tipo") != "PREVIA_NAO_TRANSMITIR" or p.get("apto_gerar_txt") is not False:
        raise ValueError("Somente previa preliminar e explicitamente nao transmissivel")
    cnpj = str(p.get("cnpj", ""))
    if not re.fullmatch(r"\d{14}", cnpj):
        raise ValueError("CNPJ da previa invalido")
    inicio, fim = _data_periodo(str(p.get("competencia", "")))
    cadastro = p.get("cadastro_preliminar") or {}
    if not isinstance(cadastro, Mapping):
        raise ValueError("Cadastro preliminar invalido")
    if cadastro and (
        cadastro.get("cnpj_empresa") != cnpj
        or cadastro.get("competencia") != p.get("competencia")
    ):
        raise ValueError("Cadastro preliminar nao corresponde ao CNPJ/competencia")
    dados_efd = cadastro.get("cadastro_efd") or {}
    dados_comp = cadastro.get("dados_complementares") or {}
    contador = cadastro.get("registro_0100_previa") or {}
    alertas: set[str] = set()
    auditoria_campos = diagnosticar_campos_txt_rascunho(p)
    integridade = conferir_integridade_documental(p)
    if not dados_efd:
        alertas.add("Cadastro 0000/0100 ainda nao carregado")
    if not contador:
        alertas.add("Contabilista 0100 nao confirmado")
    if not dados_comp:
        alertas.add("Dados complementares 0005 ainda nao confirmados")
    # COD_FIN depende apenas da declaracao referente ao periodo em elaboracao.
    codigo_finalidade = obter_cod_fin_efd_confirmado(
        p.get("confirmacoes_apuracao"), cnpj=cnpj,
        competencia=str(p.get("competencia", "")),
    )
    if not codigo_finalidade:
        alertas.add("COD_FIN do 0000 NAO confirmado; campo em branco")
    alertas.add("Dados de participacao 0150 devem ser completados e validados")
    alertas.add("D100/D190 de CT-e: ICMS a apropriar/CST ainda sob revisao")
    alertas.add("Campos PIS/COFINS C100/C170 mantidos vazios na EFD-ICMS/IPI; valores preservados na previa JSON")
    alertas.add("Bloco E e E110 apenas CANDIDATOS: ajustes, DIFAL, E111/E116, demais blocos e encerramentos gerais NAO gerados")
    alertas.add("Nao importar no PVA, nao assinar, nao transmitir")

    cadastro_0000 = {
        "COD_VER": "020",   # leiaute de 2026, nao versao de aplicativo.
        "COD_FIN": codigo_finalidade,  # confirmado somente para o periodo.
        "DT_INI": inicio,
        "DT_FIN": fim,
        "NOME": dados_efd.get("razao_social", ""),
        "CNPJ": cnpj,
        "CPF": "",
        "UF": p.get("uf", ""),
        "IE": dados_efd.get("ie", ""),
        "COD_MUN": dados_efd.get("codigo_municipio", ""),
        "IM": "",
        "SUFRAMA": "",
        "IND_PERFIL": dados_efd.get("perfil_efd", ""),
        "IND_ATIV": dados_efd.get("ind_ativ", ""),
    }
    bloco0 = [
        _linha("0000", cadastro_0000, (
            "COD_VER COD_FIN DT_INI DT_FIN NOME CNPJ CPF UF IE COD_MUN "
            "IM SUFRAMA IND_PERFIL IND_ATIV"
        ).split(), alertas),
        "|0001|0|",
    ]
    if dados_comp:
        bloco0.append(_linha("0005", {
            "FANTASIA": dados_comp.get("nome_fantasia", ""),
            "CEP": dados_comp.get("cep", ""),
            "END": dados_comp.get("logradouro", ""),
            "NUM": dados_comp.get("numero", ""),
            "COMPL": dados_comp.get("complemento", ""),
            "BAIRRO": dados_comp.get("bairro", ""),
            "FONE": dados_comp.get("fone", ""),
            "FAX": dados_comp.get("fax", ""),
            "EMAIL": dados_comp.get("email", ""),
        }, _0005, alertas))
    if contador:
        bloco0.append(_linha("0100", contador, _0100, alertas))
    # O PVA rejeita 0150 e 0200 sem qualquer referencia nos demais
    # registros emitidos. O cadastro completo continua intacto no JSON.
    # Para NF-e 55 de emissao propria, C170 NAO e exportado; portanto,
    # seus COD_ITEM nao bastam para incluir 0200 no TXT.
    documentos = p.get("documentos") or []
    transportes = p.get("transportes_d100") or []
    participantes_referenciados = {
        str((doc.get("c100") or {}).get("COD_PART") or "").strip()
        for doc in documentos
    } | {
        str((cte.get("d100") or {}).get("COD_PART") or "").strip()
        for cte in transportes
    }
    itens_referenciados: set[str] = set()
    for doc in documentos:
        c100 = doc.get("c100") or {}
        if c100.get("COD_SIT") == "02":
            continue
        if (str(c100.get("COD_MOD") or "").strip() == "55"
                and str(c100.get("IND_EMIT") or "").strip() == "0"):
            continue
        itens_referenciados.update(
            str(item.get("COD_ITEM") or "").strip()
            for item in (doc.get("c170") or [])
        )
    participantes = p.get("participantes_0150") or []
    produtos = p.get("produtos_0200") or []
    for participante in participantes:
        if str(participante.get("COD_PART") or "").strip() in participantes_referenciados:
            bloco0.append(_linha("0150", participante, _0150, alertas))
    # A unidade 0190 somente pode acompanhar registro efetivamente emitido.
    # Com a supressao do 0200 e de C170 de NF-e propria, UNID antes
    # utilizada exclusivamente pelo catalogo passa a nao ter referencias.
    # Preservar todas as unidades na memoria JSON; filtrar apenas no TXT.
    produtos_exportados = [
        produto for produto in produtos
        if str(produto.get("COD_ITEM") or "").strip() in itens_referenciados
    ]
    unidades_referenciadas = {
        str(produto.get("UNID_INV") or "").strip()
        for produto in produtos_exportados
    }
    for doc in documentos:
        c100 = doc.get("c100") or {}
        if c100.get("COD_SIT") == "02":
            continue
        if (str(c100.get("COD_MOD") or "").strip() == "55"
                and str(c100.get("IND_EMIT") or "").strip() == "0"):
            continue
        unidades_referenciadas.update(
            str(item.get("UNID") or "").strip()
            for item in (doc.get("c170") or [])
        )
    unidades = p.get("unidades_0190") or []
    for unidade in unidades:
        if str(unidade.get("UNID") or "").strip() in unidades_referenciadas:
            bloco0.append(_linha("0190", unidade, ["UNID", "DESCR"], alertas))
    for produto in produtos_exportados:
        bloco0.append(_linha("0200", produto, _0200, alertas))
    omitidos_part = sum(
        str(item.get("COD_PART") or "").strip() not in participantes_referenciados
        for item in participantes
    )
    omitidos_item = len(produtos) - len(produtos_exportados)
    omitidos_unid = sum(
        str(item.get("UNID") or "").strip() not in unidades_referenciadas
        for item in unidades
    )
    if omitidos_part or omitidos_item or omitidos_unid:
        alertas.add(
            f"Cadastros sem referencia omitidos apenas do TXT: "
            f"{omitidos_part} participante(s) 0150, {omitidos_item} item(ns) 0200 "
            f"e {omitidos_unid} unidade(s) 0190; dados preservados no JSON."
        )
    bloco0.append(f"|0990|{len(bloco0)+1}|")
    bloco_c = [f"|C001|{'0' if documentos else '1'}|"]
    qtd_c101 = 0
    for doc in documentos:
        bloco_c.append(_linha("C100", doc["c100"], _C100, alertas))
        candidato = doc.get("c101_candidato")
        if candidato is not None:
            if doc["c100"].get("IND_OPER") != "1":
                raise ValueError("C101 candidato vinculado a NF-e nao classificada como saida")
            if not isinstance(candidato, Mapping) or any(
                candidato.get(campo) is None or candidato.get(campo) == ""
                for campo in _C101
            ):
                raise ValueError("C101 candidato incompleto; nao converter ausencia em zero")
            # NAO e registro homologado, nem apuracao E300/E310.
            # Este TXT contem avisos # e nao pode ser importado no PVA.
            bloco_c.append(_linha("C101", candidato, _C101, alertas))
            qtd_c101 += 1
        c100 = doc["c100"]
        if c100.get("COD_SIT") == "02":
            if doc.get("c101_candidato") or doc.get("c170") or doc.get("c190"):
                raise ValueError("NF-e cancelada nao pode gerar C101/C170/C190")
            continue
        # PVA 12/2026: NF-e modelo 55 de emissao propria (IND_EMIT=0)
        # nao recebe C170 por padrao, inclusive quando IND_OPER=0
        # (entrada propria, p.ex. devolucao/retorno). O criterio correto
        # e IND_EMIT, nao a direcao da operacao. Preservar os itens na
        # memoria JSON e gerar C100/C190 e demais registros cabiveis.
        # Excecao: C170 com filhos C176/C177/C180/C181 requer tratamento
        # especifico; a exportacao atual nao implementa esses filhos e
        # nao pode descartar informacao assim sem revisao.
        emissao_propria = (
            str(c100.get("COD_MOD") or "").strip() == "55"
            and str(c100.get("IND_EMIT") or "").strip() == "0"
        )
        itens_c170 = doc.get("c170") or []
        if emissao_propria:
            if any(
                any(item.get(filho) for filho in ("c176", "c177", "c180", "c181",
                                                  "C176", "C177", "C180", "C181"))
                for item in itens_c170
            ):
                raise ValueError(
                    "C170 de emissao propria com filhos C176/C177/C180/C181: "
                    "escrituracao especifica ainda nao suportada. Revisar."
                )
            if itens_c170:
                alertas.add(
                    "C170 de NF-e 55/emissao propria (entrada ou saida) "
                    "omitido do TXT; itens preservados na previa JSON"
                )
        else:
            for item in itens_c170:
                bloco_c.append(_linha("C170", item, _C170, alertas))
        for grupo in doc.get("c190") or []:
            bloco_c.append(_linha("C190", grupo, _C190, alertas))
    if qtd_c101:
        alertas.add(f"{qtd_c101} registro(s) C101 somente CANDIDATOS de conferencia, sem homologacao fiscal")
    bloco_c.append(f"|C990|{len(bloco_c)+1}|")

    bloco_d = [f"|D001|{'0' if transportes else '1'}|"]
    for transporte in transportes:
        bloco_d.append(_linha("D100", transporte["d100"], _D100, alertas))
        for grupo in transporte.get("d190") or []:
            bloco_d.append(_linha("D190", grupo, _D190, alertas))
    bloco_d.append(f"|D990|{len(bloco_d)+1}|")

    memoria_e = montar_memoria_e110_rascunho(
        confirmacoes=p.get("confirmacoes_apuracao"),
        memoria_documental=p.get("memoria_pre_apuracao_e110"),
        cnpj=cnpj, competencia=str(p["competencia"]),
    )
    bloco_e = [
        "|E001|0|",
        _linha("E100", {"DT_INI": inicio, "DT_FIN": fim}, ["DT_INI", "DT_FIN"], alertas),
        _linha("E110", memoria_e["registro_e110_candidato"], list(CAMPOS_E110_SAIDA), alertas),
    ]
    bloco_e.append(f"|E990|{len(bloco_e)+1}|")

    memoria_ajustes = preparar_e111_e116(
        confirmacoes=p.get("confirmacoes_bloco_e"),
        registro_e110=memoria_e["registro_e110_candidato"],
        cnpj=cnpj, competencia=str(p["competencia"]),
    )
    memoria_bloco9 = memorizar_bloco_9([*bloco0, *bloco_c, *bloco_d, *bloco_e])
    estrutura_efd = diagnosticar_estrutura_efd([*bloco0, *bloco_c, *bloco_d, *bloco_e])
    auxiliares = montar_blocos_auxiliares_candidatos(
        cnpj=cnpj, competencia=str(p["competencia"]), uf=str(p["uf"]),
        declaracoes=p.get("confirmacoes_aplicabilidade"),
    )
    fechamento = p.get("diagnostico_fechamento") or {}
    pendencias = fechamento.get("pendencias", []) if isinstance(fechamento, Mapping) else []
    codigos_pendentes = sorted({str(x.get("codigo")) for x in pendencias if isinstance(x, Mapping)})
    avisos = [
        "# FISCALPRO - RASCUNHO TECNICO DOS BLOCOS 0/C/D/E - NAO TRANSMITIR",
        "# ATENCAO: NAO E UM SPED COMPLETO; NAO IMPORTAR NO PVA OU ENVIAR A SEFAZ.",
        "# Contem campos em branco; NAO supoe que vazios equivalem a zero.",
        "# E110 incompleto: campos sem comprovacao estao VAZIOS, NAO sao zeros; encerramentos gerais ainda ausentes.",
        f"# Empresa CNPJ: {cnpj} | Competencia: {p['competencia']} | UF: {p.get('uf', '')}",
        f"# Bloqueios de fechamento na previa: {fechamento.get('qtd_bloqueios', 'nao apurado')}",
        f"# Registros parciais: bloco 0={len(bloco0)}; C={len(bloco_c)}; D={len(bloco_d)}; E={len(bloco_e)}",
        f"# E110: {len(memoria_e['campos_confirmados'])} campo(s) declarado(s); {len(memoria_e['campos_pendentes'])} pendente(s)",
        "# Alerta: campos fiscais ainda nao homologados",
        f"# Memoria Bloco 9: {len(memoria_bloco9['linhas_9900'])} tipos 9900; "
        f"{memoria_bloco9['quantidade_linhas_total_parcial']} linhas totais candidatas, NAO exportadas.",
        "# Bloco 9 NAO adicionado: faltam apuracao e blocos obrigatorios completos.",
        f"# Blocos B/G/H/K/1: {len(auxiliares['blocos_candidatos'])} candidato(s) "
        f"revisado(s); pendentes: {', '.join(auxiliares['blocos_nao_montados']) or 'nenhum'}; NAO exportados.",
        f"# Estrutura EFD: {estrutura_efd['total_achados']} alerta(s) - diagnostico preliminar nao libera PVA.",
        f"# Blocos ausentes na previa: {', '.join(estrutura_efd['blocos_ausentes']) or 'nenhum'} (NAO presumir sem movimento).",
        f"# E111/E116: {len(memoria_ajustes['registros_e111_candidatos'])} ajuste(s) e "
        f"{len(memoria_ajustes['registros_e116_candidatos'])} obrigacao(oes) sob revisao, NAO exportados.",
        *[f"# E111/E116 pendente {item['codigo']}: {item['mensagem']}"
          for item in memoria_ajustes["pendencias"]],
        "# PRE-CHECAGEM CAMPOS NAO VALIDOS PARA PVA (nao sao zeros):",
        f"# Integridade documental: {integridade['quantidade_achados']} achado(s); nenhum resultado libera PVA.",
        *[
            f"# Integridade {item['codigo']} {item['registro']}: {item['detalhe']}"
            for item in integridade["achados"]
        ],
        *[
            f"# - {nome}: {quantidade} registro(s) pendente(s)"
            for nome, quantidade in auditoria_campos["campos_a_conferir"].items()
        ],
        *[f"# - {x}" for x in sorted(alertas)],
        "# Pendencias: " + (", ".join(codigos_pendentes) or "conferir previa JSON"),
        "# FIM DO CABECALHO DO RASCUNHO - REGISTROS ABAIXO SAO PARCIAIS",
    ]
    return "\r\n".join([*avisos, *bloco0, *bloco_c, *bloco_d, *bloco_e, ""])


def salvar_rascunho_txt(preview, destino: str | Path) -> Path:
    """Grava texto identificadamente nao transmissivel, sem mudar os XMLs."""
    caminho = Path(destino)
    if caminho.suffix.lower() != ".txt":
        raise ValueError("O rascunho deve ter extensao .txt")
    if "NAO_TRANSMITIR" not in caminho.stem.upper():
        raise ValueError("Nome do rascunho deve conter NAO_TRANSMITIR")
    texto = montar_rascunho_txt(preview)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_bytes(texto.encode("utf-8"))
    return caminho

