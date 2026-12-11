"""Registro documental assistido de E111 e E116 na EFD-ICMS/IPI.

Os registros nao sao reconstruidos automaticamente dos XMLs. So entram no
rascunho quando expressamente revisados no mesmo CNPJ e competencia, com
comprovacao individual. Codigo fiscal de UF, arrecadacao e E110 ainda exigem
conferencia externa e PVA antes de qualquer transmissao.
"""
from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from decimal import Decimal, InvalidOperation
import re

# Leiaute 020: NT 2025.001; Guia Pratico EFD-ICMS/IPI 3.2.4.
CAMPOS_E111 = ("COD_AJ_APUR", "DESCR_COMPL_AJ", "VL_AJ_APUR")
CAMPOS_E111_2027 = (*CAMPOS_E111, "IND_BENEFICIO")
_INDICADORES_BENEFICIO = frozenset({"0", "1", "2", "3", "9"})
CAMPOS_E116 = (
    "COD_OR", "VL_OR", "DT_VCTO", "COD_REC", "NUM_PROC",
    "IND_PROC", "PROC", "TXT_COMPL", "MES_REF",
)
CAMPOS_E110_POR_TIPO_AJUSTE = {
    "0": "VL_TOT_AJ_DEBITOS",
    "1": "VL_ESTORNOS_CRED",
    "2": "VL_TOT_AJ_CREDITOS",
    "3": "VL_ESTORNOS_DEB",
    "4": "VL_TOT_DED",
    "5": "DEB_ESP",
}


def _texto(valor: object, campo: str, *, maximo: int = 255) -> str:
    if valor is None:
        return ""
    if not isinstance(valor, str):
        raise ValueError(f"{campo}: campo textual precisa ser string")
    valor = valor.strip()
    if len(valor) > maximo or any(x in valor for x in ("|", "\n", "\r", "\x00")):
        raise ValueError(f"{campo}: texto invalido para SPED")
    return valor


def _valor(valor: object, campo: str, *, aceita_zero: bool = False) -> str:
    if isinstance(valor, bool) or valor is None or str(valor).strip() == "":
        raise ValueError(f"{campo}: valor precisa ser declarado")
    try:
        numero = Decimal(str(valor).strip().replace(",", "."))
    except (ValueError, InvalidOperation) as exc:
        raise ValueError(f"{campo}: valor nao numerico") from exc
    if (not numero.is_finite() or numero < 0
            or (numero == 0 and not aceita_zero)
            or numero != numero.quantize(Decimal("0.01"))):
        raise ValueError(f"{campo}: valor invalido; exige centavos e comprovacao")
    return f"{numero:.2f}"


def _validar_data_vencimento(valor: object) -> str:
    data = _texto(valor, "E116.DT_VCTO", maximo=8)
    if not re.fullmatch(r"\d{8}", data):
        raise ValueError("E116.DT_VCTO: informe DDMMAAAA")
    try:
        datetime.strptime(data, "%d%m%Y")
    except ValueError as exc:
        raise ValueError("E116.DT_VCTO: data inexistente") from exc
    return data


def _confirmar_identidade(dados: Mapping[str, object], cnpj: str, competencia: str) -> None:
    if not re.fullmatch(r"\d{14}", cnpj) or not re.fullmatch(r"(0[1-9]|1[0-2])/\d{4}", competencia):
        raise ValueError("CNPJ ou competencia invalidos no Bloco E")
    if dados and (dados.get("cnpj_empresa") != cnpj
                  or dados.get("competencia") != competencia):
        raise ValueError("E111/E116: declaracao de outro CNPJ ou competencia")


def _itens_revisados(dados: Mapping[str, object], campo: str, confirmacao: str) -> list[object]:
    itens = dados.get(campo, [])
    if itens is None:
        itens = []
    if not isinstance(itens, list):
        raise ValueError(f"{campo}: esperado lista de registros")
    if itens and dados.get("origem") != "DECLARADO_PELO_USUARIO":
        raise ValueError(f"{campo}: exige origem declarada expressamente")
    # Permitir salvar rascunhos ainda nao revisados. A confirmacao global
    # continua obrigatoria para que aparecam como candidatos fiscais.
    return itens


def preparar_e111_e116(
    *,
    confirmacoes: Mapping[str, object] | None,
    registro_e110: Mapping[str, object] | None,
    cnpj: str,
    competencia: str,
) -> dict[str, object]:
    """Gera somente candidatos manuais e suas pendencias de conciliacao."""
    dados = confirmacoes or {}
    e110 = registro_e110 or {}
    if not isinstance(dados, Mapping) or not isinstance(e110, Mapping):
        raise ValueError("Declaracoes e E110 devem ser objetos")
    _confirmar_identidade(dados, cnpj, competencia)
    origem = dados.get("origem")
    revisao_ajustes = dados.get("revisao_ajustes_e111_confirmada") is True
    revisao_obrigacoes = dados.get("revisao_obrigacoes_e116_confirmada") is True
    if (revisao_ajustes or revisao_obrigacoes) and origem != "DECLARADO_PELO_USUARIO":
        raise ValueError("Revisao E111/E116 sem origem de declaracao valida")

    lista_ajustes = _itens_revisados(
        dados, "ajustes_e111", "revisao_ajustes_e111_confirmada"
    )
    lista_obrigacoes = _itens_revisados(
        dados, "obrigacoes_e116", "revisao_obrigacoes_e116_confirmada"
    )
    e111: list[dict[str, str]] = []
    e116: list[dict[str, str]] = []
    ajustes_sem_indicador = 0
    ano_competencia = int(competencia[-4:])
    exige_indicador_2027 = ano_competencia >= 2027
    pendencias: list[dict[str, str]] = []
    totais_por_campo = {campo: Decimal("0.00") for campo in CAMPOS_E110_POR_TIPO_AJUSTE.values()}

    def pendente(codigo: str, registro: str, detalhe: str) -> None:
        pendencias.append({"codigo": codigo, "registro": registro, "mensagem": detalhe})

    for indice, item in enumerate(lista_ajustes, 1):
        if not isinstance(item, Mapping) or item.get("documentacao_validada") is not True:
            raise ValueError(f"E111 item {indice}: comprovacao fiscal nao validada")
        codigo = _texto(item.get("COD_AJ_APUR"), "E111.COD_AJ_APUR", maximo=8).upper()
        if not re.fullmatch(r"[A-Z0-9]{8}", codigo) or codigo[2] != "0" or codigo[3] not in CAMPOS_E110_POR_TIPO_AJUSTE:
            raise ValueError(f"E111 item {indice}: codigo de ajuste invalido para ICMS proprio")
        valor = _valor(item.get("VL_AJ_APUR"), "E111.VL_AJ_APUR")
        beneficio = _texto(item.get("IND_BENEFICIO"), "E111.IND_BENEFICIO", maximo=1)
        if beneficio and beneficio not in _INDICADORES_BENEFICIO:
            raise ValueError(f"E111 item {indice}: IND_BENEFICIO deve ser 0, 1, 2, 3 ou 9")
        if not beneficio and exige_indicador_2027:
            ajustes_sem_indicador += 1
            pendente(
                "E111_IND_BENEFICIO_PENDENTE", "E111",
                f"Item {indice}: conferir IND_BENEFICIO conforme leiaute vigente em 2027. "
                "Nao preencher 0 automaticamente.",
            )
        registro_e111 = {
            "COD_AJ_APUR": codigo,
            "DESCR_COMPL_AJ": _texto(item.get("DESCR_COMPL_AJ"), "E111.DESCR_COMPL_AJ"),
            "VL_AJ_APUR": valor,
        }
        if exige_indicador_2027:
            registro_e111["IND_BENEFICIO"] = beneficio
        e111.append(registro_e111)
        totais_por_campo[CAMPOS_E110_POR_TIPO_AJUSTE[codigo[3]]] += Decimal(valor)

    referencia = competencia.replace("/", "")
    for indice, item in enumerate(lista_obrigacoes, 1):
        if not isinstance(item, Mapping) or item.get("documentacao_validada") is not True:
            raise ValueError(f"E116 item {indice}: obrigacao sem comprovacao validada")
        codigo = _texto(item.get("COD_OR"), "E116.COD_OR", maximo=3)
        if not re.fullmatch(r"\d{3}", codigo):
            raise ValueError(f"E116 item {indice}: COD_OR deve ter tres digitos")
        receita = _texto(item.get("COD_REC"), "E116.COD_REC", maximo=32)
        if not receita or not re.fullmatch(r"[A-Za-z0-9./-]+", receita):
            raise ValueError(f"E116 item {indice}: codigo de receita nao validado")
        mes_ref = _texto(item.get("MES_REF"), "E116.MES_REF", maximo=6)
        if mes_ref != referencia:
            raise ValueError(f"E116 item {indice}: MES_REF difere da competencia")
        processo = _texto(item.get("NUM_PROC"), "E116.NUM_PROC", maximo=60)
        indicador = _texto(item.get("IND_PROC"), "E116.IND_PROC", maximo=1)
        if indicador and indicador not in ("0", "1", "2", "9"):
            raise ValueError("E116.IND_PROC: indicador invalido")
        if (processo and not indicador) or (indicador and not processo):
            raise ValueError("E116: numero e origem do processo devem ser informados juntos")
        e116.append({
            "COD_OR": codigo,
            "VL_OR": _valor(item.get("VL_OR"), "E116.VL_OR"),
            "DT_VCTO": _validar_data_vencimento(item.get("DT_VCTO")),
            "COD_REC": receita,
            "NUM_PROC": processo,
            "IND_PROC": indicador,
            "PROC": _texto(item.get("PROC"), "E116.PROC"),
            "TXT_COMPL": _texto(item.get("TXT_COMPL"), "E116.TXT_COMPL"),
            "MES_REF": mes_ref,
        })

    if not revisao_ajustes:
        pendente("E111_REVISAO_PENDENTE", "E111", "Confirmar expressamente os ajustes existentes ou sua ausencia.")
    if not revisao_obrigacoes:
        pendente("E116_REVISAO_PENDENTE", "E116", "Confirmar obrigacoes e vencimentos ou sua ausencia.")

    # Os totais devem ser conferidos com os campos do E110, caso disponiveis.
    for campo, total in totais_por_campo.items():
        declarado = e110.get(campo)
        if declarado is not None and str(declarado).strip():
            valor_e110 = Decimal(_valor(declarado, f"E110.{campo}", aceita_zero=True))
            if valor_e110 != total and revisao_ajustes:
                pendente("E111_E110_DIVERGENTE", "E110/E111",
                         f"{campo}: E110 {valor_e110:.2f}; soma E111 {total:.2f}.")
    recolher = e110.get("VL_ICMS_RECOLHER")
    especial = e110.get("DEB_ESP")
    # Mostrar divergencia independentemente do botao "revisado". O PVA
    # compara E110 contra E116 inclusive quando o registro filho falta.
    # Nenhuma pendencia fabrica codigo de receita, guia ou vencimento.
    total_e110 = None
    total_e116 = sum((Decimal(x["VL_OR"]) for x in e116), Decimal("0.00"))
    if recolher is not None and especial is not None and str(recolher).strip() and str(especial).strip():
        total_e110 = Decimal(_valor(recolher, "E110.VL_ICMS_RECOLHER", aceita_zero=True))
        total_e110 += Decimal(_valor(especial, "E110.DEB_ESP", aceita_zero=True))
        if total_e110 != total_e116:
            pendente("E116_E110_DIVERGENTE", "E110/E116",
                     f"E110 recolher + debito especial: R$ {total_e110:.2f}; "
                     f"E116 informado: R$ {total_e116:.2f}; "
                     f"diferenca: R$ {total_e110-total_e116:.2f}. "
                     "Revisar obrigacoes, COD_OR, COD_REC e vencimento.")
    elif e116:
        pendente("E116_AGUARDA_E110", "E110/E116",
                 "Total E110 ainda nao confirmado; nao homologar as obrigacoes.")

    if e111:
        pendente("E111_TABELA_UF", "E111", "Conferir cada COD_AJ_APUR na tabela vigente da UF e seu periodo.")
    if e116:
        pendente("E116_CODIGOS_UF", "E116", "Conferir COD_OR, COD_REC, vencimentos e recolhimentos na legislacao da UF.")

    return {
        "tipo": "MEMORIA_E111_E116_NAO_HOMOLOGADA",
        "registros_e111_candidatos": e111 if revisao_ajustes and not ajustes_sem_indicador else [],
        "registros_e116_candidatos": e116 if revisao_obrigacoes else [],
        "rascunhos_e111_nao_revisados": e111 if not revisao_ajustes or ajustes_sem_indicador else [],
        "rascunhos_e116_nao_revisados": e116 if not revisao_obrigacoes else [],
        "conciliacao_e116": {
            "total_e110": f"{total_e110:.2f}" if total_e110 is not None else None,
            "total_e116": f"{total_e116:.2f}",
            "diferenca": f"{total_e110-total_e116:.2f}" if total_e110 is not None else None,
            "com_documentacao_confirmada": revisao_obrigacoes,
        },
        "revisao_ajustes_declarada": revisao_ajustes,
        "revisao_obrigacoes_declarada": revisao_obrigacoes,
        "pendencias": pendencias,
        "apto_pva": False,
        "apto_transmitir": False,
    }


def formatar_painel_e111_e116(memoria: Mapping[str, object]) -> str:
    """Painel legivel de revisao manual, sem confundir candidato com validado."""
    confirmados_e111 = memoria.get("registros_e111_candidatos") or []
    confirmados_e116 = memoria.get("registros_e116_candidatos") or []
    rascunhos_e111 = memoria.get("rascunhos_e111_nao_revisados") or []
    rascunhos_e116 = memoria.get("rascunhos_e116_nao_revisados") or []
    pendencias = memoria.get("pendencias") or []
    linhas = [
        "E111 / E116 - CONFERENCIA DOCUMENTAL (NAO TRANSMITIR)",
        f"Ajustes E111: {len(confirmados_e111)} candidato(s); {len(rascunhos_e111)} em edicao.",
        f"Obrigacoes E116: {len(confirmados_e116)} candidato(s); {len(rascunhos_e116)} em edicao.",
        "Revisao de ajustes: " + ("DECLARADA" if memoria.get("revisao_ajustes_declarada") else "PENDENTE"),
        "Revisao de obrigacoes: " + ("DECLARADA" if memoria.get("revisao_obrigacoes_declarada") else "PENDENTE"),
        "Conciliacao E110 x E116:",
        "  E110 a recolher + debito especial: " + (
            "R$ " + str((memoria.get("conciliacao_e116") or {}).get("total_e110"))
            if (memoria.get("conciliacao_e116") or {}).get("total_e110") is not None
            else "NAO CONFERIDO"
        ),
        "  Soma das obrigacoes E116 documentadas: R$ " + str(
            (memoria.get("conciliacao_e116") or {}).get("total_e116") or "0.00"
        ),
        "  Diferenca pendente: " + (
            "R$ " + str((memoria.get("conciliacao_e116") or {}).get("diferenca"))
            if (memoria.get("conciliacao_e116") or {}).get("diferenca") is not None
            else "NAO CALCULADA"
        ),
        "Nao atribuir COD_REC, COD_OR ou vencimento sem documento fiscal.",
        "",
        "Pendencias de conferencia:",
    ]
    linhas.extend(
        f"- [{item['registro']}] {item['mensagem']}" for item in pendencias
    )
    if not pendencias:
        linhas.append("- Nenhuma divergencia interna apontada; validacao fiscal e PVA ainda necessarios.")
    linhas.extend(("", "Sem lancamento automatico de ICMS, guias ou ajustes."))
    return "\n".join(linhas)
