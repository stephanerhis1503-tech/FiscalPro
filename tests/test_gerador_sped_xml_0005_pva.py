"""Recuperar cadastro 0005 do TXT PVA sem criar endereco ficticio."""
from copy import deepcopy
from pathlib import Path

import pytest

from src.sped.gerador_xml_cadastro import CadastroEFDPreliminar
from src.sped.gerador_xml_0005_pva import (
    propor_complemento_0005_pva, validar_0005_complementar,
)
from src.sped.gerador_xml_referencia_pva import ReferenciaPVA, ler_referencia_pva

CNPJ = "68119724000273"


def _dados():
    referencia = ReferenciaPVA(
        cnpj=CNPJ, competencia="11/2026", uf="SP",
        total_linhas=178, contagem={"0005": 1},
        cadastro_0005={
            "FANTASIA": "ROTA SPORTIVA",
            "CEP": "01001000", "END": "RUA EXEMPLO",
            "NUM": "10", "COMPL": "", "BAIRRO": "CENTRO",
            "FONE": "", "FAX": "", "EMAIL": "",
        },
    )
    cadastro = CadastroEFDPreliminar(
        cnpj_empresa=CNPJ, competencia="11/2026", uf="SP",
        cadastro_efd={"razao_social": "ROTA SPORTIVA LTDA"},
    )
    return referencia, cadastro


def test_recupera_0005_sem_mudar_fontes():
    ref, cadastro = _dados()
    originais = deepcopy((ref, cadastro))
    proposta = propor_complemento_0005_pva(
        ref, cadastro, conferencia_documental_confirmada=True,
    )
    assert proposta.dados_complementares["cep"] == "01001000"
    assert proposta.dados_complementares["nome_fantasia"] == "ROTA SPORTIVA"
    assert validar_0005_complementar(proposta.dados_complementares) == []
    assert (ref, cadastro) == originais


def test_0005_divergente_nao_sobrescreve_cadastro():
    ref, cadastro = _dados()
    cadastro.dados_complementares["cep"] = "02002000"
    with pytest.raises(ValueError, match="diverge"):
        propor_complemento_0005_pva(
            ref, cadastro, conferencia_documental_confirmada=True,
        )
    assert cadastro.dados_complementares["cep"] == "02002000"


def test_bloqueia_0005_ausente_sem_documentacao_ou_outro_periodo():
    ref, cadastro = _dados()
    with pytest.raises(ValueError, match="Confirme"):
        propor_complemento_0005_pva(ref, cadastro)
    ref.cadastro_0005.clear()
    with pytest.raises(ValueError, match="nao encontrado"):
        propor_complemento_0005_pva(
            ref, cadastro, conferencia_documental_confirmada=True,
        )
    ref, cadastro = _dados()
    cadastro.competencia = "10/2026"
    with pytest.raises(ValueError, match="outra empresa"):
        propor_complemento_0005_pva(
            ref, cadastro, conferencia_documental_confirmada=True,
        )


def test_valida_dados_obrigatorios_sem_criar_numero():
    assert "bairro" in validar_0005_complementar({
        "nome_fantasia": "ROTA", "cep": "01001000",
        "logradouro": "RUA EXEMPLO",
    })
    assert validar_0005_complementar({
        "nome_fantasia": "ROTA", "cep": "01001000",
        "logradouro": "RUA EXEMPLO", "bairro": "CENTRO", "numero": "",
    }) == []


def test_leitor_preserva_campos_0005_do_pva(tmp_path: Path):
    texto = "\n".join((
        "|0000|020|0|01112026|30112026|ROTA|68119724000273||SP|162094570117|3550308|||B|1|",
        "|0001|0|",
        "|0005|ROTA SPORTIVA|01001000|RUA EXEMPLO|10||CENTRO|||contato@exemplo.com.br|",
        "|0990|4|",
        "|9999|5|",
    )) + "\n"
    arquivo = tmp_path / "pva.txt"
    arquivo.write_text(texto, encoding="utf-8")
    resultado = ler_referencia_pva(
        arquivo, cnpj_esperado=CNPJ,
        competencia_esperada="11/2026", uf_esperada="SP",
    )
    assert resultado.cadastro_0005["CEP"] == "01001000"
    assert resultado.cadastro_0005["EMAIL"] == "contato@exemplo.com.br"
