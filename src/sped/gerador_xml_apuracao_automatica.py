"""Demonstrativo automatizado (parcial) do ICMS proprio para o E110.

Consolida a memoria C/D corrigida, E111 revisado, E116, saldo declarado
e evidencias do E110. NAO deduz credito fiscal de XML, presume zero ou
homologa EFD. Propostas so entram no E110 com aceite e referencia expressos.
"""
from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation

from src.sped.gerador_xml_apuracao import ConfirmacoesICMSXML, CAMPOS_E110
from src.sped.gerador_xml_auditoria_entradas import auditar_icms_entradas
from src.sped.gerador_xml_bloco_e import montar_memoria_e110_rascunho
from src.sped.gerador_xml_correcoes_cde import aplicar_correcoes_cde
from src.sped.gerador_xml_e110_lote_local import preparar_e110_lote_sem_pva
from src.sped.gerador_xml_e111_e116 import (
    CAMPOS_E110_POR_TIPO_AJUSTE, preparar_e111_e116,
)
from src.sped.gerador_xml_txt_rascunho import _dados

CAMPOS_AJUSTES_E111 = tuple(dict.fromkeys(CAMPOS_E110_POR_TIPO_AJUSTE.values()))
# VL_TOT_DED e DEB_ESP podem tambem receber ajustes de documentos e
# recolhimentos extra-apuracao. Sem E111 nao significa automaticamente zero.
# Subtotais E111 seguem visiveis, mas nao viram o E110 final sozinhos.
CAMPOS_E111_NAO_EXCLUSIVOS = frozenset(("VL_TOT_DED", "DEB_ESP"))


def _moeda(valor: object, campo: str) -> Decimal:
    if valor is None or not str(valor).strip():
        raise ValueError(f"{campo}: valor nao documentado")
    try:
        numero = Decimal(str(valor).strip().replace(",", "."))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"{campo}: valor nao numerico") from exc
    if (not numero.is_finite() or numero < 0
            or numero != numero.quantize(Decimal("0.01"))):
        raise ValueError(f"{campo}: valor monetario invalido")
    return numero


def _debitos_c190_corrigidos(dados: Mapping[str, object]) -> tuple[str | None, int, list[str]]:
    """Totaliza todas as saidas C100/C190, exigindo integridade por nota."""
    documentos = dados.get("documentos") or []
    if not isinstance(documentos, list):
        raise ValueError("NF-e da memoria precisam ser lista")
    total = Decimal("0.00")
    conferidas = 0
    chaves: set[str] = set()
    problemas: list[str] = []
    for doc in documentos:
        if not isinstance(doc, Mapping):
            problemas.append("NF-e malformada no lote")
            continue
        c100 = doc.get("c100") or {}
        if not isinstance(c100, Mapping):
            problemas.append("C100 malformado na memoria")
            continue
        if c100.get("IND_OPER") != "1":
            continue
        if c100.get("COD_SIT") == "02":
            continue
        chave = str(doc.get("chave") or c100.get("CHV_NFE") or "")
        if not chave or chave in chaves:
            problemas.append("Chave de NF-e de saida ausente ou duplicada")
            continue
        chaves.add(chave)
        if c100.get("COD_MOD") not in ("55", "65") or c100.get("COD_SIT") != "00":
            problemas.append(f"NF-e {chave}: modelo/situacao nao conciliado")
            continue
        analiticos = doc.get("c190") or []
        if not isinstance(analiticos, list) or not analiticos:
            problemas.append(f"NF-e {chave}: C190 ausente")
            continue
        try:
            icms_c100 = _moeda(c100.get("VL_ICMS"), "C100.VL_ICMS")
            icms_c190 = sum(
                (_moeda(x.get("VL_ICMS"), "C190.VL_ICMS")
                 for x in analiticos if isinstance(x, Mapping)),
                Decimal("0.00"),
            )
            if any(not isinstance(x, Mapping) for x in analiticos):
                raise ValueError("C190 malformado")
        except ValueError as exc:
            problemas.append(f"NF-e {chave}: {exc}")
            continue
        if icms_c190 != icms_c100:
            problemas.append(f"NF-e {chave}: C100/C190 ICMS divergente")
            continue
        total += icms_c190
        conferidas += 1
    saidas = sum(
        isinstance(x, Mapping) and isinstance(x.get("c100"), Mapping)
        and x["c100"].get("IND_OPER") == "1"
        and x["c100"].get("COD_SIT") != "02" for x in documentos
    )
    if not saidas:
        problemas.append("Nenhuma NF-e de saida encontrada")
    elif conferidas != saidas:
        problemas.append(f"NF-e de saida conferidas: {conferidas}/{saidas}")
    return (f"{total:.2f}" if saidas and not problemas else None), conferidas, problemas


def _creditos_entradas_para_analise(dados: Mapping[str, object]) -> tuple[str, int, int]:
    """ICMS das entradas de NF-e; nao atesta direito ao credito."""
    observado = Decimal("0.00")
    documentos = 0
    pendentes = 0
    for doc in dados.get("documentos") or []:
        if not isinstance(doc, Mapping):
            continue
        c100 = doc.get("c100") or {}
        if c100.get("IND_OPER") != "0" or c100.get("COD_SIT") == "02":
            continue
        documentos += 1
        try:
            analiticos = doc.get("c190") or []
            if not isinstance(analiticos, list) or not analiticos:
                raise ValueError("C190 ausente")
            valores = [_moeda(item.get("VL_ICMS"), "C190.VL_ICMS") for item in analiticos]
            observado += sum(valores, Decimal("0.00"))
        except (ValueError, AttributeError):
            pendentes += 1
    return f"{observado:.2f}", documentos, pendentes


def preparar_apuracao_automatica(preview: object) -> dict[str, object]:
    """Une dados reais do periodo; retorna propostas e bloqueios por origem."""
    origem = _dados(preview)
    dados, situacao_cde = aplicar_correcoes_cde(
        origem, origem.get("correcoes_cde_documentadas"),
    )
    cnpj = str(dados.get("cnpj") or "")
    competencia = str(dados.get("competencia") or "")
    ajustes = dados.get("confirmacoes_bloco_e") or {}
    if not isinstance(ajustes, Mapping):
        raise ValueError("Bloco E invalido na previa")
    memoria_e110 = montar_memoria_e110_rascunho(
        confirmacoes=dados.get("confirmacoes_apuracao"),
        memoria_documental=dados.get("memoria_pre_apuracao_e110"),
        cnpj=cnpj, competencia=competencia,
    )
    memoria_ajustes = preparar_e111_e116(
        confirmacoes=ajustes, registro_e110=memoria_e110["registro_e110_candidato"],
        cnpj=cnpj, competencia=competencia,
    )
    debito_candidato, qtd_saidas, problemas_debitos = _debitos_c190_corrigidos(dados)
    creditos_entrada, qtd_entradas, falhas_entradas = _creditos_entradas_para_analise(dados)
    # Reexecutar a auditoria documental das entradas na memoria C/D corrigida:
    # o resultado vem dos XMLs e nunca cria VL_TOT_CREDITOS no E110.
    auditoria_entradas = auditar_icms_entradas(
        dados, verificar_xml_origem=True,
    )
    contagem_entradas = auditoria_entradas["contagem"]
    xmls_totalmente_conferidos = (
        contagem_entradas["nfe_entrada"] > 0
        and contagem_entradas["xml_conferidos"] == contagem_entradas["nfe_entrada"]
        and contagem_entradas["com_inconsistencias"] == 0
        and contagem_entradas["c190_sem_valor_legivel"] == 0
        and all(
            item["xml_origem"] == "CONFERIDO"
            for item in auditoria_entradas["documentos"]
        )
    )
    zero_destacado_comprovado = (
        xmls_totalmente_conferidos
        and _moeda(auditoria_entradas["icms_c100_total_observado"], "ICMS C100 entradas") == 0
        and _moeda(auditoria_entradas["icms_c190_total_legivel"], "ICMS C190 entradas") == 0
    )
    situacao_entradas = (
        "XML_CONFERIDO_SEM_ICMS_DESTACADO" if zero_destacado_comprovado else
        "XML_CONFERIDO_COM_ICMS_DESTACADO" if xmls_totalmente_conferidos else
        "INCONSISTENCIAS_DOCUMENTAIS" if contagem_entradas["com_inconsistencias"] else
        "XML_ORIGINAL_A_CONFERIR"
    )
    if situacao_cde["quantidade_bloqueadas"]:
        debito_candidato = None
        problemas_debitos.append(
            f"{situacao_cde['quantidade_bloqueadas']} correcao(oes) C/D bloqueada(s)"
        )
    e111_candidatos = memoria_ajustes["registros_e111_candidatos"]
    revisados = memoria_ajustes["revisao_ajustes_declarada"] is True
    ajustes_raw = ajustes.get("ajustes_e111") or []
    propostas_e111: dict[str, str] = {}
    subtotais_pendentes: dict[str, str] = {}
    if revisados and len(e111_candidatos) == len(ajustes_raw):
        totais = {campo: Decimal("0.00") for campo in CAMPOS_AJUSTES_E111}
        for item in e111_candidatos:
            campo = CAMPOS_E110_POR_TIPO_AJUSTE[item["COD_AJ_APUR"][3]]
            totais[campo] += _moeda(item["VL_AJ_APUR"], "E111.VL_AJ_APUR")
        propostas_e111 = {
            campo: f"{valor:.2f}" for campo, valor in totais.items()
            if campo not in CAMPOS_E111_NAO_EXCLUSIVOS
        }
        subtotais_pendentes = {
            campo: f"{totais[campo]:.2f}"
            for campo in CAMPOS_E111_NAO_EXCLUSIVOS
        }

    pendencias: list[str] = []
    if problemas_debitos:
        pendencias.extend(problemas_debitos[:8])
    if debito_candidato is not None:
        pendencias.append(
            "Debito C100/C190 calculado: confirmar cobertura total das operacoes, "
            "ajustes de documento e eventos antes de registrar no E110."
        )
    if not revisados:
        pendencias.append("E111: revisar ajustes ou confirmar sua ausencia documentalmente.")
    else:
        pendencias.append(
            "E111 revisado: VL_TOT_DED e DEB_ESP NAO foram preenchidos "
            "automaticamente; conferir ajustes por documento (C197/D197 e "
            "similares), deducoes e recolhimentos extra-apuracao."
        )
    if not memoria_ajustes["revisao_obrigacoes_declarada"]:
        pendencias.append("E116: conferir guias, recolhimentos e eventual ausencia de obrigacoes.")
    if falhas_entradas:
        pendencias.append(
            f"Creditos: {falhas_entradas} NF-e(s) de entrada com ICMS nao legivel."
        )
    if qtd_entradas and _moeda(creditos_entrada, "ICMS observado entradas") == 0:
        if zero_destacado_comprovado:
            pendencias.append(
                f"{qtd_entradas} NF-e de entrada com ICMS nao destacado "
                "CONFIRMADO por XML/C100/C190. Reavaliar somente natureza, "
                "creditos de transferencia, CT-e e outras fontes quando cabiveis; "
                "nao declarar VL_TOT_CREDITOS=0 por inferencia."
            )
        else:
            pendencias.append(
                f"ATENCAO: {qtd_entradas} NF-e de entrada com soma C190.VL_ICMS = 0,00; "
                "comparar XMLs, CFOP/CST e tratamento de creditos antes de concluir "
                "que nao existe ICMS aproveitavel."
            )
    pendencias.append(
        "ICMS de entradas e CT-e e apenas evidencia: classificar direito a credito "
        "por operacao; nao apropriar automaticamente."
    )
    comprovados = memoria_e110["campos_documentados"]
    debito_previamente_documentado = (
        memoria_e110["registro_e110_candidato"].get("VL_TOT_DEBITOS")
        if "VL_TOT_DEBITOS" in comprovados else None
    )
    if (debito_candidato is not None and debito_previamente_documentado is not None
            and debito_previamente_documentado != debito_candidato):
        pendencias.append(
            "E110.VL_TOT_DEBITOS documentado (" + debito_previamente_documentado
            + ") diverge do total atual C100/C190 (" + debito_candidato
            + ") apos eventos/cancelamentos. Retirar referencia antiga "
            "e reconferir antes de calcular saldo."
        )
        debito_candidato = None
    for campo in CAMPOS_E110:
        if campo not in comprovados:
            pendencias.append(f"E110.{campo}: falta valor ou referencia fiscal conferida.")
    for item in memoria_ajustes["pendencias"]:
        if item["codigo"] in ("E111_E110_DIVERGENTE", "E116_E110_DIVERGENTE"):
            pendencias.append(item["mensagem"])

    fonte = dados.get("memoria_pre_apuracao_e110") or {}
    return {
        "tipo": "PRE_APURACAO_AUTOMATICA_ICMS_NAO_HOMOLOGADA",
        "cnpj": cnpj, "competencia": competencia, "uf": str(dados.get("uf") or ""),
        "nfe_saidas_conciliadas": qtd_saidas,
        "debito_documental_c100_c190": debito_candidato,
        "ajustes_e111_propostos": propostas_e111,
        "subtotais_e111_nao_exclusivos": subtotais_pendentes,
        "ajustes_e111_revisados": revisados,
        "qtd_ajustes_e111": len(e111_candidatos),
        "icms_entrada_observado_sem_credito": creditos_entrada,
        "nfe_entradas_observadas": qtd_entradas,
        "situacao_entradas": situacao_entradas,
        "auditoria_entradas": {
            "total": contagem_entradas["nfe_entrada"],
            "xml_conferidos": contagem_entradas["xml_conferidos"],
            "inconsistencias": contagem_entradas["com_inconsistencias"],
            "icms_c100": auditoria_entradas["icms_c100_total_observado"],
            "icms_c190": auditoria_entradas["icms_c190_total_legivel"],
            "por_cfop": dict(auditoria_entradas["por_cfop"]),
            "por_cst": dict(auditoria_entradas["por_cst"]),
            "retornos_simbolicos": contagem_entradas["retorno_simbolico_documentado"],
            "credito_apropriado": None,
        },
        "icms_cte_potencial_sem_credito": str(
            fonte.get("credito_potencial_cte_condicionado") or "NAO INFORMADO"
        ),
        "saldo_anterior_documentado": (
            memoria_e110["registro_e110_candidato"].get("VL_SLD_CREDOR_ANT")
            if "VL_SLD_CREDOR_ANT" in comprovados else None
        ),
        "campos_e110_documentados": len(comprovados),
        "campos_e110_pendentes": list(memoria_e110["campos_pendentes"]),
        "status_e110": memoria_e110["situacao_calculo"],
        "saldos_derivados": {
            campo: memoria_e110["registro_e110_candidato"][campo]
            for campo in memoria_e110["campos_derivados"]
        },
        "conferencia_e116": memoria_ajustes["conciliacao_e116"],
        "correcoes_cde_aplicadas": situacao_cde["quantidade_aplicadas"],
        "correcoes_cde_bloqueadas": situacao_cde["quantidade_bloqueadas"],
        "pendencias": pendencias,
        "apto_pva": False,
        "apto_transmitir": False,
    }


def registrar_propostas_apuracao(
    preview: object,
    confirmacoes: ConfirmacoesICMSXML,
    *,
    registrar_debito: bool = False,
    registrar_ajustes: bool = False,
    referencia_debito: str = "",
    referencia_ajustes: str = "",
    conferencia_debito_confirmada: bool = False,
    conferencia_ajustes_confirmada: bool = False,
) -> tuple[ConfirmacoesICMSXML, dict[str, object]]:
    """Registra em COPIA somente propostas documentadas expressamente aceitas."""
    if not registrar_debito and not registrar_ajustes:
        raise ValueError("Selecione debito ou ajustes E111 para registrar")
    origem = _dados(preview)
    dados, situacao = aplicar_correcoes_cde(
        origem, origem.get("correcoes_cde_documentadas"),
    )
    if situacao["quantidade_bloqueadas"]:
        raise ValueError("Correcoes C/D bloqueadas; nao registrar propostas")
    # Recalcular a proposta a partir da previa ORIGINAL. O painel aplica as
    # correcoes C/D exatamente uma vez; passar 'dados' (ja corrigidos) causava
    # reaplicacao, bloqueio falso e "Debito C100/C190 nao conciliado".
    # 'dados' permanece a copia corrigida usada na gravacao documental E110.
    painel = preparar_apuracao_automatica(preview)
    if (confirmacoes.cnpj_empresa, confirmacoes.competencia) != (
        painel["cnpj"], painel["competencia"]
    ):
        raise ValueError("E110 pertence a outro CNPJ ou competencia")
    valores: dict[str, str] = {}
    referencias: dict[str, str] = {}
    if registrar_debito:
        if not conferencia_debito_confirmada:
            raise ValueError("Confirme integridade/completude do debito antes de registrar")
        if painel["debito_documental_c100_c190"] is None:
            raise ValueError("Debito C100/C190 nao conciliado; nao registrar")
        valores["VL_TOT_DEBITOS"] = painel["debito_documental_c100_c190"]
        referencias["apuracao"] = referencia_debito
    if registrar_ajustes:
        if not conferencia_ajustes_confirmada:
            raise ValueError("Confirme revisao integral dos ajustes E111")
        if not painel["ajustes_e111_revisados"] or not painel["ajustes_e111_propostos"]:
            raise ValueError("Ajustes E111 ainda nao revisados ou inconsistentes")
        valores.update(painel["ajustes_e111_propostos"])
        # O backend agrupa alguns campos de ajuste em 'creditos',
        # embora todos provenham da mesma revisao E111. As duas referencias
        # apontam ao mesmo conjunto de lancamentos conferidos.
        referencias.setdefault("apuracao", referencia_ajustes)
        referencias["creditos"] = referencia_ajustes
    # O revisor E110 exige que valores ja documentados sejam repetidos
    # literalmente para distingui-los de uma remocao. O registro automatico
    # e incremental: reenvie os valores existentes sem regravar suas
    # referencias originais. Nunca crie zeros ou campos novos por inferencia.
    anteriores = {
        campo: item["valor"]
        for campo, item in confirmacoes.campos_e110_documentados.items()
    }
    if registrar_debito and registrar_ajustes and referencia_debito != referencia_ajustes:
        # Um unico lote de dados pode ter duas fontes. O backend usa a
        # mesma categoria "apuracao" para debitos e ajustes; para que
        # cada campo conserve sua fonte correta, registrar em etapas
        # atomicas NA COPIA, sem perder validacoes.
        valores_primeira_etapa = {
            **anteriores, "VL_TOT_DEBITOS": valores.pop("VL_TOT_DEBITOS"),
        }
        parcial, _ = preparar_e110_lote_sem_pva(
            confirmacoes, previa_corrigida=dados,
            valores=valores_primeira_etapa,
            referencias={"apuracao": referencia_debito},
            conferencia_documental_confirmada=True,
        )
        base = parcial
        # A segunda passagem preserva inclusive os cinco campos ja
        # documentados do periodo, sem mexer em suas referencias.
        valores["VL_TOT_DEBITOS"] = parcial.campos_e110_documentados[
            "VL_TOT_DEBITOS"
        ]["valor"]
        referencias["apuracao"] = referencia_ajustes
    else:
        base = confirmacoes
        if registrar_debito:
            referencias["apuracao"] = referencia_debito
    valores = {
        **{
            campo: item["valor"]
            for campo, item in base.campos_e110_documentados.items()
        },
        **valores,
    }
    nova, resultado = preparar_e110_lote_sem_pva(
        base, previa_corrigida=dados, valores=valores,
        referencias=referencias, conferencia_documental_confirmada=True,
    )
    return nova, {
        "campos_documentados": resultado["campos_documentados"],
        "registrou_debito": registrar_debito,
        "registrou_ajustes": registrar_ajustes,
        "registros_e111": painel["qtd_ajustes_e111"],
        "saldo_calculado_automaticamente": resultado["saldos_derivados"],
        "creditos_cte_apropriados_automaticamente": False,
        "apto_transmitir": False,
    }


def formatar_apuracao_automatica(painel: Mapping[str, object]) -> str:
    """Painel auditavel sem confundir valor observado com valor confirmado."""
    linhas = [
        "FISCALPRO - APURACAO AUTOMATICA ICMS PROPRIO (PARCIAL)",
        f"CNPJ {painel['cnpj']} | {painel['competencia']} | UF {painel['uf']}",
        "",
        "1) DEBITOS DAS NF-e DE SAIDA",
        f"NF-e de saida conciliadas: {painel['nfe_saidas_conciliadas']}",
        "C100/C190: " + (
            "R$ " + str(painel["debito_documental_c100_c190"]) + " - PARA CONFERIR"
            if painel["debito_documental_c100_c190"] is not None
            else "BLOQUEADO - verificar divergencias de NF-e e correcao C/D"
        ),
        "",
        "2) CREDITOS (SOMENTE EVIDENCIA, NUNCA APROPRIADOS)",
        f"Soma C190.VL_ICMS das entradas (NAO e credito): R$ {painel['icms_entrada_observado_sem_credito']}",
        f"Entradas analisadas: {painel['nfe_entradas_observadas']}",
        "Auditoria das entradas: " + str(painel["situacao_entradas"]),
        "XMLs rechecados: " + str(painel["auditoria_entradas"]["xml_conferidos"])
        + "/" + str(painel["auditoria_entradas"]["total"])
        + "; divergencias: " + str(painel["auditoria_entradas"]["inconsistencias"]),
        "Por CFOP (ICMS destacado, nao credito):",
        *(
            f"  {cfop}: {dados_cfop['nfes']} NF-e; "
            f"CST {', '.join(dados_cfop['csts'])}; "
            f"ICMS R$ {dados_cfop['icms_c190']}"
            for cfop, dados_cfop in painel["auditoria_entradas"]["por_cfop"].items()
        ),
        f"Retornos simbolicos identificados: {painel['auditoria_entradas']['retornos_simbolicos']}",
        f"ICMS potencial CT-e: R$ {painel['icms_cte_potencial_sem_credito']}",
        "Elegibilidade depende da operacao e da documentacao, nao do XML isolado.",
        "",
        "3) AJUSTES E111 REVISADOS",
    ]
    if painel["ajustes_e111_propostos"]:
        linhas.extend(
            f"{campo}: R$ {valor} (revisado; registro E110 depende de confirmacao)"
            for campo, valor in painel["ajustes_e111_propostos"].items()
        )
    else:
        linhas.append("Ainda nao revisados; ausencia de registro nao significa zero.")
    if painel.get("subtotais_e111_nao_exclusivos"):
        linhas.append(
            "Subtotais E111 (NAO lancados no E110 sem outras conferencias):"
        )
        for campo, valor in sorted(
            painel["subtotais_e111_nao_exclusivos"].items()
        ):
            linhas.append(
                f"{campo}: R$ {valor} - verificar tambem ajustes documentais, "
                "deducoes e extra-apuracao."
            )
    linhas.extend((
        "",
        "4) SALDO ANTERIOR, E110 E GUIAS",
        "Saldo anterior documentado: " + (
            "R$ " + str(painel["saldo_anterior_documentado"])
            if painel["saldo_anterior_documentado"] is not None else "PENDENTE"
        ),
        f"Campos E110 documentados: {painel['campos_e110_documentados']} / 11",
        f"Situacao E110: {painel['status_e110']}",
        "E116 documentado: R$ " + str(painel["conferencia_e116"]["total_e116"]),
        "ICMS a recolher (E110 + debito especial): " + str(
            painel["conferencia_e116"].get("total_e110") or "PENDENTE"
        ),
        "Saldos derivados: " + (
            ", ".join(f"{k}={v}" for k, v in painel["saldos_derivados"].items())
            if painel["saldos_derivados"] else "PENDENTES - faltam confirmacoes"
        ),
        "",
        f"Correcoes C/D: {painel['correcoes_cde_aplicadas']} aplicadas; "
        f"{painel['correcoes_cde_bloqueadas']} bloqueadas.",
        "",
        "PENDENCIAS PARA CONCLUIR:",
    ))
    linhas.extend("- " + x for x in painel["pendencias"])
    linhas.extend((
        "",
        "PRE-APURACAO NAO HOMOLOGADA. NAO ASSINAR OU TRANSMITIR.",
    ))
    return "\n".join(linhas)
