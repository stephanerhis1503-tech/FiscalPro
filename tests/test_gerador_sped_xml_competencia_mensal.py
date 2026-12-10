"""Novo periodo reaproveita somente cadastro do estabelecimento."""
from copy import deepcopy

import pytest

from src.sped.gerador_xml_cadastro import CadastroEFDPreliminar
from src.sped.gerador_xml_competencia_mensal import (
    proxima_competencia, preparar_cadastro_mes_seguinte,
)


CNPJ = "68119724000273"


def _cadastro():
    return CadastroEFDPreliminar(
        cnpj_empresa=CNPJ, competencia="11/2026", uf="SP",
        cadastro_efd={
            "razao_social": "ROTA SPORTIVA LTDA",
            "ie": "162094570117",
            "codigo_municipio": "3550308",
            "perfil_efd": "B",
            "ind_ativ": "1",
            "nome_contador": "CONTADOR TESTE",
        },
        dados_complementares={
            "nome_fantasia": "ROTA SPORTIVA",
            "cep": "05275000", "logradouro": "VIA ANHANGUERA",
            "numero": "SN", "bairro": "JARDIM JARAGUA",
        },
    )


def test_novembro_para_dezembro_mantem_cadastro_e_nao_altera_original():
    anterior = _cadastro()
    original = deepcopy(anterior)
    dezembro = preparar_cadastro_mes_seguinte(
        anterior, competencia_origem="11/2026", cnpj=CNPJ, uf="SP",
    )
    assert dezembro.competencia == "12/2026"
    assert dezembro.cnpj_empresa == CNPJ
    assert dezembro.cadastro_efd == anterior.cadastro_efd
    assert dezembro.dados_complementares == anterior.dados_complementares
    dezembro.dados_complementares["bairro"] = "OUTRO BAIRRO"
    assert anterior == original
    assert anterior.dados_complementares["bairro"] == "JARDIM JARAGUA"
    assert "E110" not in dezembro.como_dict()
    assert "datas_entrada" not in dezembro.como_dict()
    assert "creditos" not in dezembro.como_dict()


def test_virada_ano():
    assert proxima_competencia("12/2026") == "01/2027"
    assert proxima_competencia("11/2026") == "12/2026"


@pytest.mark.parametrize("cnpj,periodo,uf", [
    ("68119724000192", "11/2026", "SP"),
    (CNPJ, "10/2026", "SP"),
    (CNPJ, "11/2026", "MG"),
])
def test_nao_copia_outra_empresa_ou_periodo(cnpj, periodo, uf):
    with pytest.raises(ValueError, match="outro CNPJ"):
        preparar_cadastro_mes_seguinte(
            _cadastro(), competencia_origem=periodo, cnpj=cnpj, uf=uf,
        )
