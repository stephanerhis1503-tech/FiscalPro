"""Testes sintenticos da auditoria documental; nao representam liberacao PVA."""
from src.sped.gerador_xml_integridade import conferir_integridade_documental


def _previa():
    return {
        "documentos": [{
            "chave": "1" * 44,
            "c100": {"CHV_NFE": "1" * 44, "VL_ICMS": "15.60", "VL_DOC": "129.99"},
            "c190": [{"CFOP": "6106", "VL_OPR": "129.99", "VL_ICMS": "15.60"}],
        }],
        "transportes_d100": [{
            "chave": "2" * 44,
            "d100": {"CHV_CTE": "2" * 44, "VL_SERV": "26.05"},
            "d190": [{"CFOP": "2353", "VL_OPR": "26.05", "VL_ICMS": ""}],
        }],
        "produtos_0200": [{"COD_ITEM": "ABC"}],
    }


def test_estrutura_coerente_nao_libera_pva():
    resultado = conferir_integridade_documental(_previa())
    assert resultado["quantidade_achados"] == 0
    assert resultado["apto_pva"] is False
    assert resultado["apto_transmitir"] is False


def test_divergencia_icms_detectada_sem_modificar_dados():
    dados = _previa()
    dados["documentos"][0]["c190"][0]["VL_ICMS"] = "12.00"
    resultado = conferir_integridade_documental(dados)
    assert any(x["codigo"] == "ICMS_C100_C190_DIVERGENTE"
               for x in resultado["achados"])
    assert dados["documentos"][0]["c100"]["VL_ICMS"] == "15.60"


def test_duplicidades_identificadas_por_tipo_documento_e_item():
    dados = _previa()
    dados["documentos"].append(dict(dados["documentos"][0]))
    dados["produtos_0200"].append({"COD_ITEM": "ABC"})
    resultado = conferir_integridade_documental(dados)
    codigos = {x["codigo"] for x in resultado["achados"]}
    assert "CHAVE_DUPLICADA" in codigos
    assert "COD_ITEM_DUPLICADO" in codigos


def test_d190_sem_icms_confirmado_nao_equivale_a_zero():
    dados = _previa()
    dados["transportes_d100"][0]["d190"][0]["VL_ICMS"] = ""
    resultado = conferir_integridade_documental(dados)
    assert resultado["quantidade_achados"] == 0


def test_valor_servico_divergente_alerta_nao_corrige():
    dados = _previa()
    dados["transportes_d100"][0]["d190"][0]["VL_OPR"] = "25.00"
    resultado = conferir_integridade_documental(dados)
    assert any(x["codigo"] == "SERVICO_D100_D190_DIVERGENTE"
               for x in resultado["achados"])
