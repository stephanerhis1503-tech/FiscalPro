"""Proposta de cadastro EFD e E116 importados do TXT PVA, com aceite expresso.

Nunca altera E110 nem concede credito ou transforma TXT PVA em escritura valida.
Cada proposta e feita sobre copia, sem sobrescrever lancamentos existentes.
"""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from decimal import Decimal, InvalidOperation

from src.sped.gerador_xml_cadastro import (
    CAMPOS_REGISTRO_0100, CadastroEFDPreliminar,
)
from src.sped.gerador_xml_e111_e116 import CAMPOS_E116, preparar_e111_e116
from src.sped.gerador_xml_referencia_pva import ReferenciaPVA


def _identidade(referencia: ReferenciaPVA, cnpj: str, competencia: str, uf: str) -> None:
    if (referencia.cnpj, referencia.competencia, referencia.uf) != (cnpj, competencia, uf):
        raise ValueError("TXT PVA pertence a outro CNPJ, competencia ou UF")
    if referencia.alertas:
        raise ValueError("TXT do PVA com alertas; confira antes de importar")


def propor_cadastro_efd_pva(
    referencia: ReferenciaPVA, *, cnpj: str, competencia: str, uf: str,
    cadastro_existente: CadastroEFDPreliminar | None = None,
    revisao_documental_confirmada: bool = False,
) -> CadastroEFDPreliminar:
    """Cadastro preliminar extraido de 0000/0100. Exige conferencia da origem."""
    _identidade(referencia, cnpj, competencia, uf)
    if cadastro_existente is not None:
        raise ValueError("Cadastro ja informado nesta sessao; nao sobrescrever")
    if not revisao_documental_confirmada:
        raise ValueError("Confirme os dados cadastrais e o contabilista antes de importar")
    cab = referencia.cadastro_0000
    cont = referencia.cadastro_0100
    if not cab or not cont:
        raise ValueError("TXT sem registro 0000 ou 0100 completo")
    from_0000 = {
        "razao_social": cab.get("NOME", "").strip(),
        "ie": cab.get("IE", "").strip(),
        "codigo_municipio": cab.get("COD_MUN", "").strip(),
        "perfil_efd": cab.get("IND_PERFIL", "").strip(),
        "ind_ativ": cab.get("IND_ATIV", "").strip(),
    }
    from_0100 = {
        interno: str(cont.get(nome, "")).strip()
        for nome, interno in CAMPOS_REGISTRO_0100
    }
    obrigatorios = [
        "razao_social", "ie", "codigo_municipio", "perfil_efd",
        "ind_ativ", "nome_contador", "cpf_contador", "crc_contador",
    ]
    dados = {**from_0000, **from_0100}
    faltantes = [x for x in obrigatorios if not dados.get(x)]
    if faltantes:
        raise ValueError(
            "Cadastro PVA incompleto: " + ", ".join(faltantes)
        )
    return CadastroEFDPreliminar(
        cnpj_empresa=cnpj, competencia=competencia, uf=uf,
        cadastro_efd=dados, fonte="TXT_PVA_REVISADO_PELO_USUARIO",
    )


def propor_e116_pva(
    referencia: ReferenciaPVA, *,
    cnpj: str, competencia: str, uf: str,
    declaracoes_atuais: Mapping[str, object],
    revisao_documental_confirmada: bool = False,
) -> dict[str, object]:
    """Importa obrigacoes expressamente conferidas, sem supor quitacao."""
    _identidade(referencia, cnpj, competencia, uf)
    if not revisao_documental_confirmada:
        raise ValueError("Confirme a obrigacao, codigos, vencimento e documentos")
    if not referencia.e110:
        raise ValueError("TXT PVA sem E110 para conferir valor das obrigacoes")
    if not referencia.e116:
        raise ValueError("TXT PVA sem obrigacoes E116")
    atuais = deepcopy(dict(declaracoes_atuais))
    if (
        atuais.get("cnpj_empresa") != cnpj or
        atuais.get("competencia") != competencia or
        atuais.get("origem") != "DECLARADO_PELO_USUARIO"
    ):
        raise ValueError("Sessao E116 de outro CNPJ, competencia ou origem")
    if atuais.get("obrigacoes_e116"):
        raise ValueError("E116 ja registrado nesta sessao; nao duplicar nem sobrescrever")
    if atuais.get("revisao_obrigacoes_e116_confirmada") is True:
        raise ValueError("E116 ja revisado nesta sessao; nao sobrescrever")
    if atual_ajustes := atuais.get("ajustes_e111"):
        if not isinstance(atual_ajustes, list):
            raise ValueError("Ajustes E111 invalidos")
    propostas: list[dict[str, object]] = []
    total = Decimal("0")
    for i, linha in enumerate(referencia.e116, 1):
        campos = linha.get("campos")
        if not isinstance(campos, Mapping) or set(campos) != set(CAMPOS_E116):
            raise ValueError(f"E116 {i} incompleto no TXT PVA")
        numero = str(campos["VL_OR"]).strip().replace(",", ".")
        try:
            valor = Decimal(numero)
        except InvalidOperation as exc:
            raise ValueError(f"E116 {i}: valor invalido") from exc
        if not valor.is_finite() or valor <= 0:
            raise ValueError(f"E116 {i}: valor deve ser positivo")
        total += valor
        propostas.append({
            **dict(campos),
            "documentacao_validada": True,
        })
    # Sem E110 inteiro nao podemos presumir DEB_ESP diferente de zero.
    # Se divergir, exigir a revisao manual em vez de criar obrigacao ficticia.
    if total != referencia.e110["recolher"]:
        raise ValueError(
            "E116 no TXT diverge do ICMS a recolher da referencia E110; "
            "verifique debitos especiais e outras obrigacoes antes de importar"
        )
    atuais["obrigacoes_e116"] = propostas
    atuais["revisao_obrigacoes_e116_confirmada"] = True
    preparar_e111_e116(
        confirmacoes=atuais, registro_e110={},
        cnpj=cnpj, competencia=competencia,
    )
    return atuais
