"""Comparar ICMS escrito em D190 e potencial CT-e sem apropriar credito."""
from copy import deepcopy

from src.sped.gerador_xml_conciliacao_creditos_e110 import (
    auditar_origens_credito_e110, formatar_auditoria_origens_credito_e110,
)


def _base():
    chave1 = "3" * 44
    chave2 = "4" * 44
    return {
        "tipo": "PREVIA_NAO_TRANSMITIR",
        "apto_gerar_txt": False,
        "cnpj": "68119724000273",
        "competencia": "12/2026",
        "uf": "SP",
        "correcoes_cde_documentadas": {
            "cnpj_empresa": "68119724000273",
            "competencia": "12/2026",
            "origem": "DECLARADO_PELO_USUARIO",
            "itens": [],
        },
        "documentos": [
            {"chave": "5" * 44,
             "c100": {"IND_OPER": "0", "COD_SIT": "00", "NUM_DOC": "452"},
             "c190": [{"CFOP": "2202", "VL_ICMS": "32.40"}]},
        ],
        "transportes_d100": [
            {"chave": chave1, "tratamento_credito": "CREDITO_A_CONFERIR",
             "icms_destacado_xml": "662.74",
             "d100": {"CHV_CTE": chave1, "NUM_DOC": "11"},
             "d190": [{"VL_ICMS": "662.74"}],
             "nfe_referenciadas": []},
            {"chave": chave2, "tratamento_credito": "CREDITO_A_CONFERIR",
             "icms_destacado_xml": "3.13",
             "d100": {"CHV_CTE": chave2, "NUM_DOC": "12"},
             "d190": [{"VL_ICMS": "3.13"}],
             "nfe_referenciadas": ["6" * 44]},
        ],
        "triagem_creditos_cte": [
            {"chave": chave1, "situacao": "POTENCIAL_CONDICIONADO",
             "credito_potencial": "662.74"},
            {"chave": chave2, "situacao": "REVISAR_NFE_CANCELADA",
             "credito_potencial": None},
        ],
    }


def test_localiza_313_cte_cancelada_sem_apropriar():
    dados = _base()
    original = deepcopy(dados)
    resultado = auditar_origens_credito_e110(dados)
    assert resultado["quantidade_cte"] == 2
    assert resultado["icms_c190_entradas"] == "32.40"
    assert resultado["icms_d190_escriturado"] == "665.87"
    assert resultado["credito_potencial_cte"] == "662.74"
    assert resultado["diferenca_d190_menos_potencial"] == "3.13"
    assert resultado["total_aritmetico_c190_mais_d190"] == "698.27"
    assert resultado["total_potencial_entradas_mais_cte"] == "695.14"
    assert resultado["d190_nao_potenciais_com_icms"][0]["numero"] == "12"
    assert resultado["d190_nao_potenciais_com_icms"][0]["situacao"] == "REVISAR_NFE_CANCELADA"
    assert resultado["credito_apropriado_e110"] is None
    assert resultado["correcoes_bloqueadas"] == 0
    assert dados == original
    texto = formatar_auditoria_origens_credito_e110(resultado)
    assert "3,13" in texto and "REVISAR_NFE_CANCELADA" in texto


def test_erro_se_cte_nao_tem_triagem_correspondente():
    import pytest
    dados = _base()
    dados["triagem_creditos_cte"].pop()
    with pytest.raises(ValueError, match="sem triagem"):
        auditar_origens_credito_e110(dados)


def test_cte_sem_credito_com_icms_zero_nao_gera_alerta():
    dados = _base()
    dados["transportes_d100"][1]["tratamento_credito"] = "SEM_CREDITO"
    dados["transportes_d100"][1]["d190"][0]["VL_ICMS"] = "0.00"
    dados["triagem_creditos_cte"][1]["situacao"] = "SEM_CREDITO_DECLARADO"
    resultado = auditar_origens_credito_e110(dados)
    assert resultado["d190_nao_potenciais_com_icms"] == []
    assert resultado["diferenca_d190_menos_potencial"] == "0.00"
