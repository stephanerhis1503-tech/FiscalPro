"""Cenarios de seguranca do D190 sem credito documentado."""
from copy import deepcopy

import pytest

from src.sped.gerador_xml_correcoes_cde import aplicar_correcoes_cde
from src.sped.gerador_xml_d190_sem_credito_lote import (
    preparar_correcao_d190_sem_credito_lote,
)


def _previa():
    chave = "35261203007310074057570010071840774103924128"
    return {
        "tipo": "PREVIA_NAO_TRANSMITIR",
        "apto_gerar_txt": False,
        "cnpj": "68119724000273",
        "competencia": "12/2026",
        "transportes_d100": [
            {
                "chave": chave, "tratamento_credito": "SEM_CREDITO",
                "d100": {
                    "CHV_CTE": chave, "IND_OPER": "0", "COD_SIT": "00",
                    "NUM_DOC": "71840774", "VL_DOC": "26.05",
                    "VL_BC_ICMS": "", "VL_ICMS": "",
                },
                "d190": [{
                    "CST_ICMS": "REVISAR_ORIGEM", "CFOP": "2353",
                    "ALIQ_ICMS": "", "VL_OPR": "26.05",
                    "VL_BC_ICMS": "", "VL_ICMS": "",
                    "CST_ORIGINAL_XML": "00", "BASE_ICMS_XML": "26.05",
                    "ICMS_DESTACADO_XML": "3.13",
                    "BASE_ICMS_XML_INFORMADA": True,
                    "ICMS_XML_INFORMADO": True, "REDUCAO_BC_XML": "",
                }],
            },
        ],
    }


def _propor(p, existentes=None):
    return preparar_correcao_d190_sem_credito_lote(
        p,
        referencia="CT-e XML original e revisao fiscal documental",
        justificativa="Enquadramento do tomador confirmado sem direito a credito",
        cst_fiscal_confirmado="090",
        correcoes_existentes=existentes,
    )


def test_correcao_seis_campos_sem_apropriar_credito():
    p = _previa()
    original = deepcopy(p)
    propostas, resumo = _propor(p)
    assert resumo["quantidade_cte"] == 1
    assert resumo["quantidade_campos"] == 6
    assert resumo["icms_destacado_xml_sem_credito"] == "3.13"
    assert resumo["apropriacao_credito_e110"] is False
    assert {(i["registro"], i["campo"], i["valor_corrigido"]) for i in propostas} == {
        ("D190", "CST_ICMS", "090"),
        ("D190", "VL_BC_ICMS", "0.00"),
        ("D190", "VL_ICMS", "0.00"),
        ("D190", "VL_RED_BC", "0.00"),
        ("D100", "VL_BC_ICMS", "0.00"),
        ("D100", "VL_ICMS", "0.00"),
    }
    declarado = {
        "cnpj_empresa": p["cnpj"], "competencia": p["competencia"],
        "origem": "DECLARADO_PELO_USUARIO", "itens": propostas,
    }
    copia, diagnostico = aplicar_correcoes_cde(p, declarado)
    assert diagnostico["quantidade_aplicadas"] == 6
    assert diagnostico["quantidade_bloqueadas"] == 0
    assert copia["transportes_d100"][0]["d190"][0]["ICMS_DESTACADO_XML"] == "3.13"
    assert copia["transportes_d100"][0]["tratamento_credito"] == "SEM_CREDITO"
    assert p == original


def test_reimportacao_nao_gera_duplicatas():
    p = _previa()
    propostas, _ = _propor(p)
    with pytest.raises(ValueError, match="Nenhum D190"):
        _propor(p, existentes=propostas)


def test_bloqueia_substituicao_de_correcoes_existentes():
    p = _previa()
    propostas, _ = _propor(p)
    conflitante = [dict(propostas[0], valor_corrigido="000")]
    with pytest.raises(ValueError, match="divergente"):
        _propor(p, existentes=conflitante)


def test_nao_aceita_cst_sem_confirmacao():
    with pytest.raises(ValueError, match="CST 090"):
        preparar_correcao_d190_sem_credito_lote(
            _previa(),
            referencia="Revisao documental",
            justificativa="Sem credito da entrada",
            cst_fiscal_confirmado="000",
        )


def test_sem_credito_nao_copia_icms_xml():
    p = _previa()
    p["transportes_d100"][0]["d190"][0]["ICMS_DESTACADO_XML"] = "5.73"
    propostas, _ = _propor(p)
    for item in propostas:
        if item["campo"] == "VL_ICMS":
            assert item["valor_corrigido"] == "0.00"


def test_nao_altera_cte_que_ainda_exige_revisao_credito():
    p = _previa()
    elegivel = deepcopy(p["transportes_d100"][0])
    elegivel["chave"] = "5" * 44
    elegivel["d100"]["CHV_CTE"] = "5" * 44
    elegivel["tratamento_credito"] = "CREDITO_A_CONFERIR"
    p["transportes_d100"].append(elegivel)
    propostas, resumo = _propor(p)
    assert resumo["quantidade_cte"] == 1
    assert {i["chave"] for i in propostas} == {p["transportes_d100"][0]["chave"]}
