"""Testes do reaproveitamento 0200 sem herdar apuracao ou outras competencias."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from src.sped.gerador_xml_reaproveitar_0200 import (
    propor_reaproveitamento_0200,
    aplicar_reaproveitamento_0200,
    validar_reaproveitamento_0200,
)

BASE = {"COD_ITEM": "CAP-488BC", "TIPO_ITEM": "00", "COD_BARRA": "7899730948736",
        "COD_NCM": "65061090", "CEST": "0101300", "UNID_INV": "UNID"}


def anterior():
    return {
        "tipo": "PREVIA_NAO_TRANSMITIR", "cnpj": "68119724000273",
        "competencia": "11/2026", "uf": "SP",
        "produtos_0200": [deepcopy(BASE)],
        "tipos_item_confirmados": {"3" * 44: {"CAP-488BC": "00"}},
        # Apuracao anterior nao deve transitar nem ser comparada.
        "confirmacoes_apuracao": {"VL_SLD_CREDOR_ANT": "999999.99"},
    }


def atual():
    produto = deepcopy(BASE)
    produto["TIPO_ITEM"] = "REVISAR"
    return SimpleNamespace(
        cnpj="68119724000273", competencia="12/2026", uf="SP",
        produtos_0200=[produto], diagnostico_catalogo={},
        confirmacoes_apuracao={"diferente": "do mes atual"},
        reaproveitamento_0200={},
    )


def test_reaproveita_item_id_entica_sem_copiar_apuracao():
    p = atual()
    proposta = propor_reaproveitamento_0200(
        p, anterior(), arquivo_fonte="PREVIA_11_2026.json")
    assert not proposta["confirmado_pelo_usuario"]
    proposta["confirmado_pelo_usuario"] = True
    diag = aplicar_reaproveitamento_0200(p, proposta)
    assert p.produtos_0200[0]["TIPO_ITEM"] == "00"
    assert p.confirmacoes_apuracao == {"diferente": "do mes atual"}
    assert diag["qtd_tipos_pendentes"] == 0
    assert diag["catalogo_homologado"] is False


def test_rejeita_cnpj_diferente_e_competencia_futura():
    p = atual()
    origem = anterior()
    origem["cnpj"] = "00000000000000"
    with pytest.raises(ValueError, match="CNPJ"):
        propor_reaproveitamento_0200(p, origem, arquivo_fonte="nov.json")
    origem = anterior()
    origem["competencia"] = "01/2027"
    with pytest.raises(ValueError, match="anterior"):
        propor_reaproveitamento_0200(p, origem, arquivo_fonte="nov.json")


def test_divergencia_ean_nunca_reclassifica():
    p = atual()
    p.produtos_0200[0]["COD_BARRA"] = "7899000000000"
    with pytest.raises(ValueError, match="Nenhum SKU"):
        propor_reaproveitamento_0200(p, anterior(), arquivo_fonte="nov.json")
    assert p.produtos_0200[0]["TIPO_ITEM"] == "REVISAR"


def test_precisa_confirmacao_expressa():
    p = atual()
    proposta = propor_reaproveitamento_0200(
        p, anterior(), arquivo_fonte="nov.json")
    with pytest.raises(ValueError, match="confirmacao"):
        aplicar_reaproveitamento_0200(p, proposta)
    assert p.produtos_0200[0]["TIPO_ITEM"] == "REVISAR"


def test_nao_aplica_se_identidade_mudou_apos_proposta():
    p = atual()
    proposta = propor_reaproveitamento_0200(
        p, anterior(), arquivo_fonte="nov.json")
    proposta["confirmado_pelo_usuario"] = True
    p.produtos_0200[0]["COD_NCM"] = "00000000"
    with pytest.raises(ValueError, match="alterados"):
        aplicar_reaproveitamento_0200(p, proposta)
    assert p.produtos_0200[0]["TIPO_ITEM"] == "REVISAR"


def test_validacao_rejeita_classificacao_adulterada():
    p = atual()
    proposta = propor_reaproveitamento_0200(
        p, anterior(), arquivo_fonte="nov.json")
    proposta["confirmado_pelo_usuario"] = True
    proposta["itens"]["CAP-488BC"]["TIPO_ITEM"] = "02"
    with pytest.raises(ValueError, match="incompleta"):
        validar_reaproveitamento_0200(
            proposta, cnpj=p.cnpj, competencia=p.competencia, uf=p.uf)
