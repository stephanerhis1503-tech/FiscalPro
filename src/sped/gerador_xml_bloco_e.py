"""Preparacao documental do Bloco E para TXT de desenvolvimento, NAO TRANSMITIR.

Guia Pratico EFD-ICMS/IPI 3.2.4, secao Bloco E, registros E001, E100,
E110 e E990. O E110 exige todos os campos monetarios; exportar um deles
sem comprovacao nao equivale a informar valor zero ou homologar apuracao.

Esta etapa documenta um unico periodo mensal candidato para verificacao.
Nao se destina a importacao no PVA; nao produz E111/E116 nem credito
ICMS dos CT-e, DIFAL/FCP, ST, ajustes ou recolhimentos presumidos.
"""
from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
import re

# Campos na ordem exata do E110 (apos REG), Guia 3.2.4, pagina 226.
CAMPOS_E110_SAIDA = (
    "VL_TOT_DEBITOS", "VL_AJ_DEBITOS", "VL_TOT_AJ_DEBITOS",
    "VL_ESTORNOS_CRED", "VL_TOT_CREDITOS", "VL_AJ_CREDITOS",
    "VL_TOT_AJ_CREDITOS", "VL_ESTORNOS_DEB", "VL_SLD_CREDOR_ANT",
    "VL_SLD_APURADO", "VL_TOT_DED", "VL_ICMS_RECOLHER",
    "VL_SLD_CREDOR_TRANSPORTAR", "DEB_ESP",
)


# Documentos a verificar antes de confirmar cada campo E110. Nenhuma
# exigencia nesta tabela substitui a verificacao do Guia Pratico/PVA.
FONTES_CONFERENCIA_E110 = {
    "VL_TOT_DEBITOS": "Concilie saidas tributadas C100/C190, ajustes e completude das NF-e.",
    "VL_AJ_DEBITOS": "Confira ajustes de debito e seus codigos na legislacao da UF.",
    "VL_TOT_AJ_DEBITOS": "Confronte ajustes de debito documentados e E111, quando aplicavel.",
    "VL_ESTORNOS_CRED": "Verifique estornos de credito de ICMS documentados.",
    "VL_TOT_CREDITOS": "Confira entradas creditaveis e CT-e; credito potencial nao e apropriado.",
    "VL_AJ_CREDITOS": "Verifique ajustes de credito com suporte documental.",
    "VL_TOT_AJ_CREDITOS": "Confronte ajustes de credito e E111, quando aplicavel.",
    "VL_ESTORNOS_DEB": "Verifique estornos de debito com justificativa fiscal.",
    "VL_SLD_CREDOR_ANT": "Concilie o saldo transportado da EFD anterior.",
    "VL_SLD_APURADO": "Calcule somente apos confirmar debitos, creditos e ajustes.",
    "VL_TOT_DED": "Verifique deducoes e respectivos fundamentos.",
    "VL_ICMS_RECOLHER": "Confronte saldo, deducoes e recolhimentos exigidos.",
    "VL_SLD_CREDOR_TRANSPORTAR": "Valide o saldo credor a transportar ao periodo seguinte.",
    "DEB_ESP": "Confronte debitos especiais e eventual detalhamento/recolhimento.",
}


def checklist_e110(registro: Mapping[str, str]) -> list[dict[str, str]]:
    """Lista evidencias faltantes sem interpretar branco como zero."""
    return [
        {"campo": campo, "situacao": "CONFIRMADO" if registro.get(campo) else "PENDENTE",
         "conferencia": FONTES_CONFERENCIA_E110[campo]}
        for campo in CAMPOS_E110_SAIDA
    ]



def formatar_checklist_e110_para_tela(memoria: Mapping[str, object]) -> str:
    """Representacao somente leitura do checklist, sem apuracao de tributo."""
    registro = memoria.get("registro_e110_candidato", {})
    itens = memoria.get("checklist_conferencia_e110", [])
    if not isinstance(registro, Mapping) or not isinstance(itens, list):
        raise ValueError("Memoria E110 invalida para exibicao")
    confirmados = sum(1 for item in itens if item["situacao"] == "CONFIRMADO")
    pendentes = [item["campo"] for item in itens if item["situacao"] != "CONFIRMADO"]
    documentos = set(memoria.get("campos_documentados") or ())
    derivados = set(memoria.get("campos_derivados") or ())
    linhas = [
        "BLOCO E - CHECKLIST DOCUMENTAL DO E110 (SOMENTE CONFERENCIA)",
        f"Campos declarados: {confirmados} de {len(CAMPOS_E110_SAIDA)}",
        f"PVA E110: {len(pendentes)} campo(s) obrigatorio(s) ainda vazio(s).",
        "Campos pendentes: " + (", ".join(pendentes) if pendentes else "nenhum"),
        f"Campos com referencia documental: {len(documentos)} de 11 campos-base.",
        f"Campos de saldo calculados apos conciliacao: {len(derivados)} de 3.",
        "Para documentar: clique Informar campo E110 documentado; confira valor e referencia.",
        "Para concluir os 3 saldos: concilie transferencia e documentos; nao invente zeros.",
        "Declarado nao significa homologado. Campos vazios NAO sao zero.",
        "Nenhum valor aqui autoriza credito de CT-e, calculo de recolhimento ou PVA.",
        "",
    ]
    referencias = memoria.get("referencias_documentais") or {}
    for item in itens:
        campo = item["campo"]
        valor = registro.get(campo) or ""
        exibir_valor = f"R$ {str(valor).replace('.', ',')}" if valor else "NAO INFORMADO"
        situacao = (
            "CALCULADO_DA_MEMORIA_CONFERIDA" if campo in (
                memoria.get("campos_derivados") or ()
            ) else "DOCUMENTADO_A_CONFERIR" if campo in referencias else
            "DECLARADO_SEM_COMPROVACAO" if valor else "PENDENTE"
        )
        linhas.extend((
            f"{campo} - {situacao} | {exibir_valor}",
            f"  Referencia: {referencias[campo]}" if campo in referencias else
            "  Derivado de 11 campos documentados e 2 conciliacoes expressas."
            if campo in (memoria.get("campos_derivados") or ()) else
            "  Referencia documental nao registrada.",
            f"  Conferir: {item['conferencia']}",
            "",
        ))
    saidas = memoria.get("icms_saida_xml_para_conferencia")
    cte = memoria.get("credito_cte_potencial_nao_apropriado")
    linhas.extend((
        "VALORES DOCUMENTAIS (NAO LEVAR AUTOMATICAMENTE AO E110):",
        "ICMS destacado nas saidas: "
        + (f"R$ {str(saidas).replace('.', ',')}" if saidas is not None else "NAO INFORMADO"),
        "ICMS potencial de CT-e, NAO APROPRIADO: "
        + (f"R$ {str(cte).replace('.', ',')}" if cte is not None else "NAO INFORMADO"),
        "",
        "SPED TXT DEFINITIVO BLOQUEADO. Conferir E111/E116, demais blocos e PVA.",
    ))
    return "\n".join(linhas)


def _confirmar_valor(texto: object, campo: str) -> str:
    if isinstance(texto, bool) or texto is None:
        raise ValueError(f"{campo}: valor nao declarado")
    try:
        numero = Decimal(str(texto).replace(",", "."))
    except (ValueError, InvalidOperation, TypeError) as exc:
        raise ValueError(f"{campo}: valor nao numerico") from exc
    if not numero.is_finite() or numero < 0 or numero != numero.quantize(Decimal("0.01")):
        raise ValueError(f"{campo}: valor nao negativo com ate duas casas decimais")
    return f"{numero:.2f}"


def montar_memoria_e110_rascunho(
    *,
    confirmacoes: Mapping[str, object] | None,
    memoria_documental: Mapping[str, object] | None,
    cnpj: str,
    competencia: str,
) -> dict[str, object]:
    """Transfere somente o saldo anterior declarado, nunca o ICMS das vendas.

    O valor total de debitos (188,50 na conferencia Rota) e evidencia dos
    documentos, nao prova a completude da apuracao.
    """
    if not re.fullmatch(r"\d{14}", cnpj) or not re.fullmatch(r"(0[1-9]|1[0-2])/\d{4}", competencia):
        raise ValueError("Identificacao de apuracao invalida")
    dados = confirmacoes or {}
    fonte = memoria_documental or {}
    if not isinstance(dados, Mapping) or not isinstance(fonte, Mapping):
        raise ValueError("Confirmacoes e memoria do E110 precisam ser objetos")
    if dados and (
        dados.get("cnpj_empresa") != cnpj or dados.get("competencia") != competencia
    ):
        raise ValueError("Confirmacoes E110 de outro estabelecimento/competencia")
    if fonte and (
        fonte.get("cnpj") != cnpj or fonte.get("competencia") != competencia
    ):
        raise ValueError("Memoria E110 de outro estabelecimento/competencia")
    e110: dict[str, str] = {campo: "" for campo in CAMPOS_E110_SAIDA}
    saldo = dados.get("saldo_credor_anterior_informado")
    if saldo is not None:
        if dados.get("origem") != "DECLARADO_PELO_USUARIO":
            raise ValueError("Saldo anterior E110 sem origem de declaracao validada")
        e110["VL_SLD_CREDOR_ANT"] = _confirmar_valor(saldo, "VL_SLD_CREDOR_ANT")

    # Campos base explicitamente documentados, vinculados a este CNPJ e
    # competencia. O saldo anterior somente declarado nao e evidenciado.
    comprovacoes = dados.get("campos_e110_documentados") or {}
    if not isinstance(comprovacoes, Mapping):
        raise ValueError("Comprovacoes E110 invalidas")
    from src.sped.gerador_xml_apuracao import CAMPOS_E110
    referencias_documentais: dict[str, str] = {}
    for campo, item in comprovacoes.items():
        if campo not in CAMPOS_E110 or not isinstance(item, Mapping):
            raise ValueError("Campo de comprovacao E110 invalido")
        referencia = item.get("referencia")
        if not isinstance(referencia, str) or not 8 <= len(referencia.strip()) <= 200:
            raise ValueError("Referencia documental E110 invalida")
        numero = _confirmar_valor(item.get("valor"), campo)
        if campo == "VL_SLD_CREDOR_ANT" and saldo is not None and numero != e110[campo]:
            raise ValueError("Saldo declarado e comprovado E110 divergentes")
        e110[campo] = numero
        referencias_documentais[campo] = referencia.strip()

    # Somente informativo, nao vai ao E110.
    icms_documental = fonte.get("total_icms_c190_saidas_xml")
    if icms_documental is not None:
        icms_documental = _confirmar_valor(icms_documental, "ICMS documental das vendas")
    credito_cte = fonte.get("credito_potencial_cte_condicionado")
    if credito_cte is not None:
        credito_cte = _confirmar_valor(credito_cte, "Credito potencial de CT-e")

    # Tres saldos derivados da apuracao nao devem ser digitados. Eles
    # somente entram no registro candidato quando os 11 campos BASE possuem
    # referencia e as duas reconciliacoes especificas foram declaradas.
    # Antes disso, a simulacao permanece interna: sem imposto final.
    from src.sped.gerador_xml_apuracao import conferir_apuracao_icms
    revisao_transferencia = dados.get("revisao_transferencia_credito")
    conciliacao_documental = dados.get("conciliacao_documental")

    def confirmado(grupo: object, nome: str) -> bool:
        if grupo is None:
            return False
        if not isinstance(grupo, Mapping):
            raise ValueError(f"{nome}: declaracao invalida")
        referencia = grupo.get("referencia")
        if grupo.get("confirmado") is not True or not isinstance(referencia, str):
            raise ValueError(f"{nome}: confirmacao documental invalida")
        if not 8 <= len(referencia.strip()) <= 200 or any(
            ord(char) < 32 or char == "|" for char in referencia
        ):
            raise ValueError(f"{nome}: referencia documental invalida")
        return True

    transferencia_revisada = confirmado(revisao_transferencia, "Transferencia E110")
    documentos_conciliados = confirmado(conciliacao_documental, "Documentos E110")
    campos_base = {
        campo: e110[campo] for campo in CAMPOS_E110 if campo in referencias_documentais
    }
    conferencia = conferir_apuracao_icms(
        campos_base, set(referencias_documentais),
        transferencia_credito_revisada=transferencia_revisada,
        documentos_conciliados=documentos_conciliados,
    )
    saldo_derivado = {}
    if conferencia.situacao == "MEMORIA_CONFERIDA":
        saldo_derivado = {
            "VL_SLD_APURADO": conferencia.saldo_apurado,
            "VL_ICMS_RECOLHER": conferencia.icms_a_recolher,
            "VL_SLD_CREDOR_TRANSPORTAR": conferencia.saldo_credor_transportar,
        }
        e110.update(saldo_derivado)
    pendentes = [campo for campo in CAMPOS_E110_SAIDA if not e110[campo]]
    return {
        "registro_e110_candidato": e110,
        "campos_pendentes": pendentes,
        "campos_confirmados": sorted(set(CAMPOS_E110_SAIDA) - set(pendentes)),
        "checklist_conferencia_e110": checklist_e110(e110),
        "referencias_documentais": referencias_documentais,
        "campos_documentados": sorted(referencias_documentais),
        "campos_derivados": sorted(saldo_derivado),
        "situacao_calculo": conferencia.situacao,
        "revisao_transferencia_documentada": transferencia_revisada,
        "conciliacao_documental_confirmada": documentos_conciliados,
        "icms_saida_xml_para_conferencia": icms_documental,
        "credito_cte_potencial_nao_apropriado": credito_cte,
        "periodicidade": "MENSAL_PRELIMINAR_A_CONFERIR",
        "situacao": (
            "APURACAO_DOCUMENTADA_CANDIDATA_PVA"
            if conferencia.situacao == "MEMORIA_CONFERIDA"
            else "RASCUNHO_APURACAO_INCOMPLETA"
        ),
        "apto_pva": False,
        "apto_transmitir": False,
    }
