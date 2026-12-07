"""Complementacao assistida do registro 0005 da EFD ICMS/IPI.

Somente copia dados expressos e conferidos no TXT PVA do mesmo estabelecimento,
sem fabricar fantasia, CEP, endereco ou outros campos opcionais.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
import re

from src.sped.gerador_xml_cadastro import CadastroEFDPreliminar
from src.sped.gerador_xml_referencia_pva import ReferenciaPVA


CAMPOS_0005_CADASTRO = {
    "FANTASIA": "nome_fantasia", "CEP": "cep", "END": "logradouro",
    "NUM": "numero", "COMPL": "complemento", "BAIRRO": "bairro",
    "FONE": "fone", "FAX": "fax", "EMAIL": "email",
}


def validar_0005_complementar(dados: object) -> list[str]:
    """Retorna pendencias estruturais sem atribuir valores ficticios."""
    if not isinstance(dados, dict):
        return ["dados complementares nao informados"]
    faltantes: list[str] = []
    for campo in ("nome_fantasia", "cep", "logradouro", "bairro"):
        if not str(dados.get(campo) or "").strip():
            faltantes.append(campo)
    cep = str(dados.get("cep") or "").strip()
    if cep and not re.fullmatch(r"\d{8}", cep):
        faltantes.append("cep: informar 8 digitos")
    limites = {
        "nome_fantasia": 60, "logradouro": 60, "numero": 10,
        "complemento": 60, "bairro": 60, "fone": 11, "fax": 11,
    }
    for campo, limite in limites.items():
        if len(str(dados.get(campo) or "")) > limite:
            faltantes.append(f"{campo}: excede {limite} caracteres")
    for campo in ("fone", "fax"):
        valor = str(dados.get(campo) or "")
        if valor and not re.fullmatch(r"\\d{10,11}", valor):
            faltantes.append(f"{campo}: informar DDD e telefone numericos")
    email = str(dados.get("email") or "").strip()
    if email and not re.fullmatch(r"[^\\s@]+@[^\\s@]+\\.[^\\s@]+", email):
        faltantes.append("email invalido")
    if any("|" in str(v) or "\\r" in str(v) or "\\n" in str(v)
           for v in dados.values()):
        faltantes.append("campos com delimitadores invalidos")
    return faltantes


def propor_complemento_0005_pva(
    referencia: ReferenciaPVA,
    cadastro: CadastroEFDPreliminar,
    *,
    conferencia_documental_confirmada: bool = False,
) -> CadastroEFDPreliminar:
    """Preserva campos existentes, recusa conflito e exige aceite expresso."""
    if not conferencia_documental_confirmada:
        raise ValueError("Confirme os dados de endereco e cadastro do estabelecimento")
    if referencia.alertas:
        raise ValueError("TXT PVA contem alertas; revise antes de importar 0005")
    if (referencia.cnpj, referencia.competencia, referencia.uf) != (
        cadastro.cnpj_empresa, cadastro.competencia, cadastro.uf
    ):
        raise ValueError("TXT PVA e cadastro de outra empresa, competencia ou UF")
    if not referencia.cadastro_0005:
        raise ValueError("Registro 0005 nao encontrado no TXT PVA de referencia")
    if set(referencia.cadastro_0005) != set(CAMPOS_0005_CADASTRO):
        raise ValueError("Registro 0005 incompleto no TXT do PVA")
    novos = deepcopy(cadastro.dados_complementares)
    for campo_txt, campo_cadastro in CAMPOS_0005_CADASTRO.items():
        valor = str(referencia.cadastro_0005[campo_txt]).strip()
        existente = str(novos.get(campo_cadastro) or "").strip()
        if existente and valor and existente != valor:
            raise ValueError(
                f"Registro 0005.{campo_txt} diverge do cadastro ja salvo; "
                "revise o campo manualmente"
            )
        if valor and not existente:
            novos[campo_cadastro] = valor
    faltantes = validar_0005_complementar(novos)
    if faltantes:
        raise ValueError(
            "Registro 0005 ainda incompleto: " + ", ".join(faltantes)
        )
    return replace(cadastro, dados_complementares=novos)
