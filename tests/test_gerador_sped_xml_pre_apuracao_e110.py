"""Regressao de pre-apuracao documental, sem apropriar debitos/creditos."""
from types import SimpleNamespace
from decimal import Decimal
from src.sped.gerador_xml_pre_apuracao_e110 import montar_pre_apuracao_e110


def documento(chave, numero, vl_icms, grupos):
    return SimpleNamespace(
        chave=chave,
        c100={
            "IND_OPER": "1", "COD_MOD": "55", "COD_SIT": "00",
            "NUM_DOC": str(numero), "VL_ICMS": vl_icms,
        },
        c190=[
            {
                "REG": "C190", "CFOP": cfop,
                "VL_ICMS": icms, "VL_OPR": operacao,
            }
            for cfop, icms, operacao in grupos
        ],
    )


def previa(documentos, resumo="188.50", cte="26.86"):
    return SimpleNamespace(
        cnpj="68119724000273",
        competencia="11/2026",
        documentos=documentos,
        resumo={"icms_destacado_saidas_xml": resumo},
        resumo_creditos_cte={
            "credito_potencial_condicionado": cte,
            "credito_apropriado": None,
        },
        confirmacoes_apuracao={
            "saldo_credor_anterior_informado": "0.00",
            "creditos_transferencia_por_chave": {
                "3" * 44: "0.00",
            },
        },
    )


def test_rota_conciliacao_c100_c190_sem_assumir_e110():
    docs = [
        documento("1" * 44, 127, "71.50", [("6106", "71.50", "649.95")]),
        documento("2" * 44, 161, "117.00", [("5106", "117.00", "649.95")]),
    ]
    resultado = montar_pre_apuracao_e110(previa(docs))
    assert resultado.total_icms_c190_saidas_xml == "188.50"
    assert resultado.total_icms_c100_saidas_xml == "188.50"
    assert resultado.quantidade_nfes_saida_conferidas == 2
    assert resultado.icms_c190_por_cfop["6106"]["vl_icms"] == "71.50"
    assert resultado.icms_c190_por_cfop["5106"]["vl_icms"] == "117.00"
    assert resultado.credito_potencial_cte_condicionado == "26.86"
    assert resultado.saldo_credor_anterior_declarado == "0.00"
    assert resultado.creditos_transferencia_declarados_por_chave["3" * 44] == "0.00"
    assert resultado.sugestao_e110_vl_tot_debitos is None
    assert resultado.sugestao_e110_vl_tot_creditos is None
    assert resultado.icms_a_recolher is None
    assert resultado.credito_cte_apropriado is None
    assert not resultado.apto_para_txt


def test_divergencia_c100_c190_vira_pendencia_nao_e110():
    doc = documento("1" * 44, 127, "10.00", [("6106", "9.00", "129.99")])
    result = montar_pre_apuracao_e110(previa([doc], resumo="9.00"))
    assert result.total_icms_c190_saidas_xml == "9.00"
    assert any("difere de C190" in x for x in result.pendencias)
    assert not result.apto_para_txt
    assert result.icms_a_recolher is None


def test_total_desconhecido_nao_vira_zero_confirmado():
    doc = documento("1" * 44, 127, "15.60", [("6106", "15.60", "129.99")])
    x = previa([doc], resumo="15.60")
    x.confirmacoes_apuracao = {}
    x.resumo_creditos_cte["credito_potencial_condicionado"] = "0.00"
    result = montar_pre_apuracao_e110(x)
    assert result.saldo_credor_anterior_declarado is None
    assert any("Saldo credor anterior" in p for p in result.pendencias)
    assert result.sugestao_e110_vl_tot_creditos is None


def test_documento_invalido_nao_soma_como_debito():
    doc = documento("1" * 44, 127, "15.60", [("6106", "NAO_CALCULADO", "129.99")])
    result = montar_pre_apuracao_e110(previa([doc], resumo="0.00"))
    assert result.quantidade_nfes_saida_conferidas == 0
    assert result.total_icms_c190_saidas_xml == "0.00"
    assert any("nao numerico" in p for p in result.pendencias)
    assert result.icms_a_recolher is None


def test_candidato_debito_icms_do_lote_quando_c100_c190_conferem():
    documentos = [
        documento("1" * 44, 127, "71.50", [("6106", "71.50", "649.95")]),
        documento("2" * 44, 161, "117.00", [("5106", "117.00", "649.95")]),
    ]
    resultado = montar_pre_apuracao_e110(previa(documentos))
    assert resultado.icms_proprio_debito_candidato_lote == "188.50"
    assert resultado.conciliacao_c100_c190_sem_divergencias is True
    assert resultado.sugestao_e110_vl_tot_debitos is None
    assert resultado.icms_a_recolher is None
    assert resultado.apto_para_txt is False


def test_sem_candidato_se_houver_divergencia_c100_c190():
    p = previa([documento("1" * 44, 127, "15.60", [("6106", "10.00", "129.99")])],
               resumo="10.00")
    resultado = montar_pre_apuracao_e110(p)
    assert resultado.icms_proprio_debito_candidato_lote is None
    assert resultado.conciliacao_c100_c190_sem_divergencias is False
    assert resultado.apto_para_txt is False
