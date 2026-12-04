"""DIFAL documental nao e recolhimento ou credito de ICMS proprio."""
from src.sped.gerador_xml_difal import triar_difal_nfe, resumir_difal_nfe, formatar_painel_difal_nfe

CNPJ = "68119724000273"
CHAVE = "35261168119724000273550020000001591442085802"


def analisar(**kw):
    d = dict(chave=CHAVE, numero="159", direcao="SAIDA", uf_emitente="SP",
             uf_destino="RJ", ind_final="1", ind_ie_dest="9", id_dest="2",
             valores_total_xml={"vFCPUFDest": "0.00",
                                "vICMSUFDest": "10.40",
                                "vICMSUFRemet": "0.00"})
    d.update(kw)
    return triar_difal_nfe(**d)


def test_nfe_159_difal_candidato_sem_apuracao():
    item = analisar()
    assert item["status"] == "C101_CANDIDATO_NAO_HOMOLOGADO"
    assert item["c101_candidato"]["VL_ICMS_UF_DEST"] == "10.40"
    assert item["c101_candidato"]["VL_FCP_UF_DEST"] == "0.00"
    resumo = resumir_difal_nfe([item])
    assert resumo["difal_uf_destino_documentado"] == "10.40"
    assert resumo["fcp_uf_destino_documentado"] == "0.00"
    assert resumo["difal_recolher"] is None
    assert not resumo["apuracao_e300_e310_concluida"]
    texto = formatar_painel_difal_nfe([item], resumo, cnpj=CNPJ, competencia="11/2026")
    assert "NF-e 159" in texto
    assert "C101: CANDIDATO" in texto
    assert "E300/E310/E316 NAO GERADOS" in texto


def test_total_ausente_nao_equivale_zero():
    item = analisar(valores_total_xml={"vICMSUFDest": "10.40",
                                         "vFCPUFDest": "",
                                         "vICMSUFRemet": "0.00"})
    assert item["status"] == "REVISAR_TOTAL_XML_INCOMPLETO"
    assert item["valores_xml"]["vFCPUFDest"] is None
    assert item["c101_candidato"] is None


def test_nfe_interna_nao_gera_difal():
    assert analisar(uf_destino="SP", id_dest="1") is None


def test_nao_contribuinte_precisa_ser_identificado_no_xml():
    item = analisar(ind_ie_dest="1")
    assert item["status"] == "FORA_HIPOTESE_C101_NAO_CONTRIBUINTE"
    assert item["c101_candidato"] is None


def test_resumo_por_uf_nao_se_confunde_com_e110():
    rj = analisar()
    mg = analisar(chave="35261168119724000273550020000001611558037748",
                  numero="161", uf_destino="MG",
                  valores_total_xml={"vICMSUFDest": "15.00",
                                     "vFCPUFDest": "1.00",
                                     "vICMSUFRemet": "0.00"})
    resumo = resumir_difal_nfe([rj, mg])
    assert set(resumo["por_uf"]) == {"RJ", "MG"}
    assert resumo["difal_uf_destino_documentado"] == "25.40"
    assert resumo["fcp_uf_destino_documentado"] == "1.00"
    assert resumo["difal_recolher"] is None
