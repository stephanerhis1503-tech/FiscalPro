"""Inicio seguro de competencia mensal EFD ICMS/IPI.

Reaproveita exclusivamente cadastro do mesmo estabelecimento, mantendo
separados documentos, creditos, saldos, apuracoes e confirmacoes fiscais.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import date
import re

from src.sped.gerador_xml_cadastro import CadastroEFDPreliminar


def proxima_competencia(competencia: str) -> str:
    if not re.fullmatch(r"(0[1-9]|1[0-2])/\d{4}", competencia):
        raise ValueError("Competencia de origem invalida")
    mes, ano = map(int, competencia.split("/"))
    if mes == 12:
        return f"01/{ano + 1:04d}"
    return f"{mes + 1:02d}/{ano:04d}"


def preparar_cadastro_mes_seguinte(
    cadastro: CadastroEFDPreliminar,
    *,
    competencia_origem: str,
    cnpj: str,
    uf: str,
) -> CadastroEFDPreliminar:
    """Devolve cadastro novo, sem nenhum dado ou confirmacao do mes anterior.

    A data da proxima competencia vem da origem, nunca do relogio do Windows.
    Qualquer campo permanente que tenha mudado deve ser corrigido na fonte.
    """
    if not isinstance(cadastro, CadastroEFDPreliminar):
        raise ValueError("Cadastro anterior nao esta disponivel ou validado")
    if (cadastro.cnpj_empresa, cadastro.competencia, cadastro.uf) != (
        cnpj, competencia_origem, uf
    ):
        raise ValueError("Cadastro de outro CNPJ, periodo ou UF")
    destino = proxima_competencia(competencia_origem)
    # O dataclass revalida o cadastro; dicts independentes para impedir
    # modificacoes retroativas no periodo de origem.
    return replace(
        cadastro,
        competencia=destino,
        cadastro_efd=dict(cadastro.cadastro_efd),
        dados_complementares=dict(cadastro.dados_complementares),
        fonte="CADASTRO_REAPROVEITADO_DE_" + competencia_origem.replace("/", "-"),
    )
