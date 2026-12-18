"""Revisao documental de blocos auxiliares do PVA, sem presumir dispensa.

Somente propõe sem movimento quando existem abertura/encerramento e
indicadores expressos; requer confirmacao fiscal alem do TXT.
"""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy

from src.sped.gerador_xml_aplicabilidade_blocos import (
    SITUACOES_POR_BLOCO, analisar_aplicabilidade_blocos,
)
from src.sped.gerador_xml_blocos_estrutura import CAMPOS_1010
from src.sped.gerador_xml_referencia_pva import ReferenciaPVA


def propor_blocos_auxiliares_pva(
    referencia: ReferenciaPVA, *,
    declaracoes_atuais: Mapping[str, object],
    referencia_documental: str,
    revisao_fiscal_confirmada: bool = False,
) -> tuple[dict[str, object], dict[str, object]]:
    if not revisao_fiscal_confirmada:
        raise ValueError("Confirme inventario, CIAP, RCPE e registros do Bloco 1")
    if referencia.alertas:
        raise ValueError("TXT PVA contem alertas; revisar referencia antes de importar")
    if not isinstance(referencia_documental, str) or not 8 <= len(referencia_documental.strip()) <= 200 or any(
        ord(c) < 32 or c in "|<>" for c in referencia_documental
    ):
        raise ValueError("Referencia documental invalida (8 a 200 caracteres)")
    declaracoes = deepcopy(dict(declaracoes_atuais))
    if (
        declaracoes.get("cnpj_empresa"), declaracoes.get("competencia"),
        declaracoes.get("uf"), declaracoes.get("origem")
    ) != (
        referencia.cnpj, referencia.competencia, referencia.uf,
        "DECLARADO_PELO_USUARIO",
    ):
        raise ValueError("Empresa, competencia, UF ou origem nao correspondem ao TXT PVA")
    if referencia.uf == "DF":
        raise ValueError("Bloco B no DF exige revisao especifica; nao importar em lote")
    atuais = declaracoes.get("blocos")
    if not isinstance(atuais, dict):
        raise ValueError("Declaracoes dos blocos invalidas")
    propostos = []
    mantidos = []
    para_revisar = []
    for bloco in ("G", "H", "K", "1"):
        registro = referencia.blocos_auxiliares.get(bloco)
        if not isinstance(registro, Mapping):
            para_revisar.append(f"{bloco}: sem informacao no TXT")
            continue
        if registro.get("aberturas") != 1 or registro.get("encerramentos") != 1:
            para_revisar.append(f"{bloco}: abertura/encerramento incompletos")
            continue
        if registro.get("registros_adicionais"):
            para_revisar.append(f"{bloco}: ha registros que exigem escrituracao")
            continue
        indicador = registro.get("indicador")
        indicadores = {}
        if bloco == "1":
            valores = registro.get("indicadores_1010")
            if (
                indicador != "0" or not isinstance(valores, list)
                or len(valores) != len(CAMPOS_1010)
                or any(v != "N" for v in valores)
            ):
                para_revisar.append("1: registro 1010 incompleto, com S ou IND_MOV nao confirmado")
                continue
            indicadores = dict(zip(CAMPOS_1010, valores))
        elif indicador != "1":
            para_revisar.append(f"{bloco}: indicador de movimento nao corresponde a sem dados")
            continue
        existente = atuais.get(bloco)
        if existente is not None:
            if (
                existente.get("situacao") != SITUACOES_POR_BLOCO[bloco][0]
                or existente.get("revisado") is not True
                or (bloco == "1" and existente.get("indicadores_1010") != indicadores)
            ):
                raise ValueError(f"Bloco {bloco}: existe revisao conflitante; nao sobrescrever")
            mantidos.append(bloco)
            continue
        atuais[bloco] = {
            "situacao": SITUACOES_POR_BLOCO[bloco][0],
            "revisado": True,
            "referencia": referencia_documental.strip(),
            **({"indicadores_1010": indicadores} if bloco == "1" else {}),
        }
        propostos.append(bloco)
    analisar_aplicabilidade_blocos(
        cnpj=referencia.cnpj, competencia=referencia.competencia,
        uf=referencia.uf, declaracoes=declaracoes,
    )
    return declaracoes, {
        "blocos_propostos": propostos,
        "blocos_ja_revisados": mantidos,
        "blocos_nao_inferidos": para_revisar,
        "apto_transmitir": False,
    }
