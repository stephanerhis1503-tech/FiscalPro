"""Conferencia documental de DIFAL/FCP por UF: E300, E310 e E316.

Base: Guia Pratico EFD-ICMS/IPI 3.2.4, setembro/2026, bloco E.
Nao presume saldo, imposto, pagamento ou ausencia de movimento dos XMLs.
Campos monetarios devem ser expressamente declarados, inclusive zeros.
Registros candidatos destinam-se apenas a memoria interna, nunca ao PVA.
"""
from __future__ import annotations

import calendar
from collections.abc import Mapping
from datetime import datetime
from decimal import Decimal, InvalidOperation
import re

from src.sped.gerador_xml_cadastro import UFS_BR

CAMPOS_E310 = (
    "VL_SLD_CRED_ANT_DIFAL",
    "VL_TOT_DEBITOS_DIFAL",
    "VL_OUT_DEB_DIFAL",
    "VL_TOT_CREDITOS_DIFAL",
    "VL_OUT_CRED_DIFAL",
    "VL_SLD_DEV_ANT_DIFAL",
    "VL_DEDUCOES_DIFAL",
    "VL_RECOL_DIFAL",
    "VL_SLD_CRED_TRANSPORTAR_DIFAL",
    "DEB_ESP_DIFAL",
    "VL_SLD_CRED_ANT_FCP",
    "VL_TOT_DEB_FCP",
    "VL_OUT_DEB_FCP",
    "VL_TOT_CRED_FCP",
    "VL_OUT_CRED_FCP",
    "VL_SLD_DEV_ANT_FCP",
    "VL_DEDUCOES_FCP",
    "VL_RECOL_FCP",
    "VL_SLD_CRED_TRANSPORTAR_FCP",
    "DEB_ESP_FCP",
)
CAMPOS_E316 = (
    "COD_OR", "VL_OR", "DT_VCTO", "COD_REC", "NUM_PROC",
    "IND_PROC", "PROC", "TXT_COMPL", "MES_REF",
)
CODIGOS_E316 = frozenset(("000", "003", "006", "090"))
ZERO = Decimal("0.00")
CENTAVO = Decimal("0.01")


def _periodo(competencia: str) -> tuple[str, str]:
    m = re.fullmatch(r"(0[1-9]|1[0-2])/(20\d{2})", competencia)
    if not m:
        raise ValueError("Competencia DIFAL precisa ser MM/AAAA")
    mes, ano = int(m[1]), int(m[2])
    return f"01{mes:02d}{ano:04d}", f"{calendar.monthrange(ano, mes)[1]:02d}{mes:02d}{ano:04d}"


def _texto(valor: object, campo: str, *, maximo: int = 255) -> str:
    if not isinstance(valor, str):
        raise ValueError(f"{campo}: texto obrigatorio")
    valor = valor.strip()
    if len(valor) > maximo or any(c in valor for c in "|\r\n\x00"):
        raise ValueError(f"{campo}: caracteres proibidos ou tamanho excessivo")
    return valor


def _valor(valor: object, campo: str) -> str:
    if isinstance(valor, bool) or valor is None or str(valor).strip() == "":
        raise ValueError(f"{campo}: valor nao confirmado; zero deve ser expresso")
    try:
        bruto = Decimal(str(valor).strip().replace(",", "."))
    except (ValueError, InvalidOperation) as exc:
        raise ValueError(f"{campo}: valor nao numerico") from exc
    if not bruto.is_finite() or bruto < 0 or bruto != bruto.quantize(CENTAVO):
        raise ValueError(f"{campo}: valor negativo, nao finito ou superior a duas casas")
    return f"{bruto:.2f}"


def _e316(item: Mapping[str, object], competencia: str, indice: int) -> dict[str, str]:
    if item.get("documentacao_validada") is not True:
        raise ValueError(f"E316 item {indice}: comprovacao nao validada")
    referencia = _texto(item.get("referencia_documental"), "E316.referencia_documental", maximo=200)
    if len(referencia) < 8:
        raise ValueError("E316: referencia documental obrigatoria")
    codigo = _texto(item.get("COD_OR"), "E316.COD_OR", maximo=3)
    if codigo not in CODIGOS_E316:
        raise ValueError("E316.COD_OR fora da tabela 5.4 para DIFAL/FCP")
    receita = _texto(item.get("COD_REC"), "E316.COD_REC", maximo=64)
    if not receita or not re.fullmatch(r"[A-Za-z0-9./-]+", receita):
        raise ValueError("E316.COD_REC precisa ser comprovado na UF")
    vencimento = _texto(item.get("DT_VCTO"), "E316.DT_VCTO", maximo=8)
    try:
        if not re.fullmatch(r"\d{8}", vencimento):
            raise ValueError("Formato invalido")
        datetime.strptime(vencimento, "%d%m%Y")
    except ValueError as exc:
        raise ValueError("E316.DT_VCTO deve ser data real DDMMAAAA") from exc
    referencia_mes = _texto(item.get("MES_REF"), "E316.MES_REF", maximo=6)
    if not re.fullmatch(r"(0[1-9]|1[0-2])\d{4}", referencia_mes):
        raise ValueError("E316.MES_REF invalido")
    if (int(referencia_mes[2:]), int(referencia_mes[:2])) > (
        int(competencia[3:]), int(competencia[:2])
    ):
        raise ValueError("E316.MES_REF posterior a competencia")
    processo = _texto(item.get("NUM_PROC", ""), "E316.NUM_PROC", maximo=60)
    origem = _texto(item.get("IND_PROC", ""), "E316.IND_PROC", maximo=1)
    descricao = _texto(item.get("PROC", ""), "E316.PROC")
    if any((processo, origem, descricao)) and not all((processo, origem, descricao)):
        raise ValueError("E316: NUM_PROC, IND_PROC e PROC precisam ser completos juntos")
    if origem and origem not in {"0", "1", "2", "9"}:
        raise ValueError("E316.IND_PROC invalido")
    return {
        "COD_OR": codigo,
        "VL_OR": _valor(item.get("VL_OR"), "E316.VL_OR"),
        "DT_VCTO": vencimento,
        "COD_REC": receita,
        "NUM_PROC": processo,
        "IND_PROC": origem,
        "PROC": descricao,
        "TXT_COMPL": _texto(item.get("TXT_COMPL", ""), "E316.TXT_COMPL"),
        "MES_REF": referencia_mes,
    }


def modelo_conferencia_difal(
    *, cnpj: str, competencia: str, uf_origem: str,
    ufs_destino: list[str],
) -> dict[str, object]:
    """Modelo editavel: todos os valores vazios, inclusive os possiveis zeros."""
    _periodo(competencia)
    if not re.fullmatch(r"\d{14}", cnpj) or uf_origem not in UFS_BR:
        raise ValueError("CNPJ/UF invalido no modelo")
    ufs = {}
    for uf in sorted(set(ufs_destino)):
        if uf not in UFS_BR or uf == uf_origem:
            raise ValueError("UF de destino invalida para conferencia DIFAL")
        ufs[uf] = {
            "revisado": False,
            "referencia_documental": "",
            "documentos_conciliados": False,
            "codigos_receita_conferidos": False,
            "e310": {
                "IND_MOV_FCP_DIFAL": "",
                **{nome: "" for nome in CAMPOS_E310},
            },
            "e316": [],
        }
    return {
        "cnpj_empresa": cnpj, "competencia": competencia,
        "uf_origem": uf_origem, "origem": "DECLARADO_PELO_USUARIO",
        "ufs": ufs,
    }


def preparar_e300_e310_e316(
    *, cnpj: str, competencia: str, uf_origem: str,
    declaracoes: Mapping[str, object] | None,
    triagens: list[Mapping[str, object]] | None = None,
) -> dict[str, object]:
    """Confere registros e obrigações por UF; nao calcula o imposto dos XMLs."""
    periodo_inicio, periodo_fim = _periodo(competencia)
    if not re.fullmatch(r"\d{14}", cnpj) or uf_origem not in UFS_BR:
        raise ValueError("Identificacao DIFAL invalida")
    dados = declaracoes if declaracoes is not None else {}
    if not isinstance(dados, Mapping):
        raise ValueError("Declaracoes DIFAL precisam ser objeto")
    if dados and (
        dados.get("cnpj_empresa"), dados.get("competencia"), dados.get("uf_origem"),
        dados.get("origem"),
    ) != (cnpj, competencia, uf_origem, "DECLARADO_PELO_USUARIO"):
        raise ValueError("Declaracoes DIFAL de outro CNPJ, competencia, UF ou origem")
    informados = dados.get("ufs") or {}
    if not isinstance(informados, Mapping):
        raise ValueError("Declaracoes DIFAL precisam estar separadas por UF")
    triagens = triagens or []
    if not isinstance(triagens, list):
        raise ValueError("Triagens DIFAL invalidas")
    ufs_documentos: set[str] = set()
    for item in triagens:
        if not isinstance(item, Mapping):
            raise ValueError("Triagem DIFAL precisa ser objeto")
        uf_doc = item.get("uf_destino")
        if not isinstance(uf_doc, str) or uf_doc not in UFS_BR:
            raise ValueError("UF invalida na triagem DIFAL")
        ufs_documentos.add(uf_doc)

    ufs = sorted(ufs_documentos | set(informados))
    pendencias: list[dict[str, str]] = []
    candidatos: dict[str, dict[str, object]] = {}

    def apontar(uf: str, codigo: str, detalhe: str) -> None:
        pendencias.append({"uf": uf, "codigo": codigo, "detalhe": detalhe})

    for uf in ufs:
        if uf not in UFS_BR:
            raise ValueError("UF desconhecida no DIFAL")
        if uf == uf_origem:
            apontar(uf, "E300_ORIGEM_REVISAR", "E300 da UF origem exige avaliacao especifica (dispensa desde 2019).")
            continue
        item = informados.get(uf)
        if item is None:
            apontar(uf, "E300_SEM_DECLARACAO", "Conferir apuracao DIFAL/FCP e guias por UF.")
            continue
        if not isinstance(item, Mapping):
            raise ValueError(f"UF {uf}: conferencia precisa ser objeto")
        e310 = item.get("e310") or {}
        if not isinstance(e310, Mapping):
            raise ValueError(f"UF {uf}: E310 precisa ser objeto")
        if set(e310) - ({ "IND_MOV_FCP_DIFAL" } | set(CAMPOS_E310)):
            raise ValueError(f"UF {uf}: campo E310 desconhecido")
        obrigacoes = item.get("e316") or []
        if not isinstance(obrigacoes, list):
            raise ValueError(f"UF {uf}: E316 precisa ser lista")
        # Verificar declaracoes preenchidas ainda em edicao sem promover
        # um rascunho a candidato fiscal.
        campos_validados: dict[str, str] = {}
        for campo, valor in e310.items():
            if campo == "IND_MOV_FCP_DIFAL":
                if valor not in ("", "0", "1"):
                    raise ValueError(f"UF {uf}: IND_MOV_FCP_DIFAL deve ser 0 ou 1")
                continue
            if valor is not None and str(valor).strip():
                campos_validados[campo] = _valor(valor, f"{uf}.E310.{campo}")
        obr_validadas = []
        for i, obrigacao in enumerate(obrigacoes, start=1):
            if not isinstance(obrigacao, Mapping):
                raise ValueError(f"UF {uf}: E316 item {i} invalido")
            obr_validadas.append(_e316(obrigacao, competencia, i))
        if item.get("revisado") is not True:
            apontar(uf, "E310_REVISAO_PENDENTE", "Concluir comprovacao e revisao dos campos E310/E316.")
            continue
        referencia = _texto(item.get("referencia_documental"), f"{uf}.referencia_documental", maximo=200)
        if len(referencia) < 8:
            raise ValueError(f"UF {uf}: referencia da apuracao obrigatoria")
        if item.get("documentos_conciliados") is not True:
            apontar(uf, "DIFAL_DOCUMENTOS_NAO_CONCILIADOS", "Conferir notas, devolucoes, ajustes e saldos.")
        if item.get("codigos_receita_conferidos") is not True:
            apontar(uf, "DIFAL_CODIGOS_UF_NAO_REVISADOS", "Conferir COD_OR, COD_REC e vencimento na UF.")
        faltantes = sorted(set(CAMPOS_E310) - set(campos_validados))
        indicador = e310.get("IND_MOV_FCP_DIFAL")
        if faltantes or indicador not in ("0", "1"):
            apontar(uf, "E310_CAMPOS_PENDENTES", "Campos faltantes (zero nao pode ser presumido): " + ", ".join(faltantes))
            continue
        numeros = {chave: Decimal(valor) for chave, valor in campos_validados.items()}
        total_obrigacoes = sum((Decimal(r["VL_OR"]) for r in obr_validadas), ZERO)
        recolher = sum((numeros[campo] for campo in (
            "VL_RECOL_DIFAL", "DEB_ESP_DIFAL", "VL_RECOL_FCP", "DEB_ESP_FCP",
        )), ZERO)
        if total_obrigacoes != recolher:
            apontar(
                uf, "E316_E310_DIVERGENTE",
                f"UF {uf}: E310 DIFAL/FCP a recolher R$ {recolher:.2f}; "
                f"E316 obrigacoes comprovadas R$ {total_obrigacoes:.2f}; "
                f"diferenca R$ {recolher - total_obrigacoes:.2f}. "
                "Conferir COD_OR, COD_REC, vencimento e valores das guias; "
                "nao gerar E316 ficticio.",
            )
        if indicador == "0" and any(
            numeros[campo] > ZERO for campo in (
                "VL_TOT_DEBITOS_DIFAL", "VL_OUT_DEB_DIFAL", "VL_TOT_CREDITOS_DIFAL",
                "VL_OUT_CRED_DIFAL", "VL_TOT_DEB_FCP", "VL_OUT_DEB_FCP",
                "VL_TOT_CRED_FCP", "VL_OUT_CRED_FCP", "DEB_ESP_DIFAL", "DEB_ESP_FCP",
            )
        ):
            apontar(uf, "IND_MOV_DIFAL_INCONSISTENTE",
                    "IND_MOV=0 exige revisar os debitos, creditos e ajustes do periodo; "
                    "saldo anterior positivo nao constitui operacao corrente.")
        for sufixo in ("DIFAL", "FCP"):
            # Validacoes do Guia Pratico: saldo devedor antes de deducoes
            # e saldo credor a transportar dependem dos debitos e creditos
            # documentados. Nao derivar apenas do valor XML da NF-e.
            if sufixo == "DIFAL":
                debitos = numeros["VL_TOT_DEBITOS_DIFAL"] + numeros["VL_OUT_DEB_DIFAL"]
                creditos = (
                    numeros["VL_SLD_CRED_ANT_DIFAL"]
                    + numeros["VL_TOT_CREDITOS_DIFAL"]
                    + numeros["VL_OUT_CRED_DIFAL"]
                )
            else:
                debitos = numeros["VL_TOT_DEB_FCP"] + numeros["VL_OUT_DEB_FCP"]
                creditos = (
                    numeros["VL_SLD_CRED_ANT_FCP"]
                    + numeros["VL_TOT_CRED_FCP"]
                    + numeros["VL_OUT_CRED_FCP"]
                )
            saldo_devedor = max(debitos - creditos, ZERO)
            saldo_credor = max(creditos - debitos, ZERO)
            if numeros[f"VL_SLD_DEV_ANT_{sufixo}"] != saldo_devedor:
                apontar(uf, "E310_SALDO_DEV_" + sufixo + "_DIVERGENTE",
                        f"VL_SLD_DEV_ANT_{sufixo} diverge de debitos menos creditos.")
            esperado_transportar = max(saldo_credor + numeros[f"VL_DEDUCOES_{sufixo}"] - saldo_devedor, ZERO)
            if numeros[f"VL_SLD_CRED_TRANSPORTAR_{sufixo}"] != esperado_transportar:
                apontar(uf, "E310_SALDO_CRED_" + sufixo + "_DIVERGENTE",
                        f"VL_SLD_CRED_TRANSPORTAR_{sufixo} diverge dos saldos e deducoes.")
            deducoes = numeros[f"VL_DEDUCOES_{sufixo}"]
            esperado_recol = max(saldo_devedor - deducoes, ZERO)
            if numeros[f"VL_RECOL_{sufixo}"] != esperado_recol:
                apontar(uf, "E310_RECOL_" + sufixo + "_DIVERGENTE",
                        f"VL_RECOL_{sufixo} diverge de saldo devedor menos deducoes.")
        if any(p["uf"] == uf for p in pendencias):
            continue
        candidatos[uf] = {
            "e300": {"UF": uf, "DT_INI": periodo_inicio, "DT_FIN": periodo_fim},
            "e310": {"IND_MOV_FCP_DIFAL": indicador, **campos_validados},
            "e316": obr_validadas,
            "referencia_documental": referencia,
        }

    return {
        "tipo": "MEMORIA_DIFAL_FCP_POR_UF_NAO_HOMOLOGADA",
        "cnpj": cnpj, "competencia": competencia, "uf_origem": uf_origem,
        "candidatos_por_uf": candidatos,
        "ufs_sem_candidato": [uf for uf in ufs if uf not in candidatos],
        "pendencias": pendencias,
        "total_pendencias": len(pendencias),
        "apto_pva": False,
        "apto_transmitir": False,
    }


def linhas_e300_e310_e316(memoria: Mapping[str, object]) -> list[str]:
    """Serializa somente registros candidatos, sem criar arquivo transmissivel."""
    linhas: list[str] = []
    for uf, dados in sorted(memoria["candidatos_por_uf"].items()):
        e300 = dados["e300"]
        e310 = dados["e310"]
        linhas.append(f"|E300|{uf}|{e300['DT_INI']}|{e300['DT_FIN']}|")
        linhas.append("|E310|" + "|".join([
            e310["IND_MOV_FCP_DIFAL"],
            *(e310[campo].replace(".", ",") for campo in CAMPOS_E310),
        ]) + "|")
        for obrigacao in dados["e316"]:
            linhas.append("|E316|" + "|".join(
                obrigacao[campo].replace(".", ",") if campo == "VL_OR" else obrigacao[campo]
                for campo in CAMPOS_E316
            ) + "|")
    return linhas


def formatar_painel_e300(memoria: Mapping[str, object]) -> str:
    linhas = [
        "CONFERENCIA E300/E310/E316 POR UF - NAO TRANSMITIR",
        f"CNPJ {memoria['cnpj']}  Competencia {memoria['competencia']}",
        f"UFs com registros candidatos: {len(memoria['candidatos_por_uf'])}",
        f"UFs sem apuracao confirmada: {', '.join(memoria['ufs_sem_candidato']) or 'nenhuma'}",
        f"Pendencias: {memoria['total_pendencias']}",
    ]
    for item in memoria["pendencias"]:
        linhas.append(f"- {item['uf']}: {item['codigo']} - {item['detalhe']}")
    linhas.append("Os registros candidatos nao comprovam completude documental nem validacao do PVA.")
    return "\n".join(linhas)
