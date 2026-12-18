"""O primeiro TXT e somente rascunho: nao importar nem transmitir."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
import pytest

from src.sped.gerador_xml_txt_rascunho import montar_rascunho_txt, salvar_rascunho_txt

CNPJ = "68119724000273"

def previa():
    cadastro = {
        "cnpj_empresa": CNPJ, "competencia": "11/2026",
        "cadastro_efd": {
            "razao_social": "EMPRESA TESTE", "ie": "123456789",
            "codigo_municipio": "3550308", "perfil_efd": "B", "ind_ativ": "1",
        },
        "registro_0100_previa": {"NOME": "CONTADOR TESTE"},
        "dados_complementares": {"nome_fantasia": "EMPRESA TESTE"},
    }
    return {
        "tipo": "PREVIA_NAO_TRANSMITIR",
        "cnpj": CNPJ, "competencia": "11/2026", "uf": "SP",
        "apto_gerar_txt": False,
        "cadastro_preliminar": cadastro,
        "participantes_0150": [
            {"COD_PART":"11111111000191","NOME":"TRANSPORTADORA TESTE",
             "COD_PAIS":"1058","CNPJ":"11111111000191","COD_MUN":"3550308"}
        ],
        "unidades_0190":[{"UNID":"UNID","DESCR":"UNIDADE"}],
        "produtos_0200":[{"COD_ITEM":"CAP-001","DESCR_ITEM":"CAPACETE",
                          "COD_BARRA":"7891234567895","UNID_INV":"UNID",
                          "TIPO_ITEM":"00","COD_NCM":"65061090","CEST":"0101300"}],
        "documentos": [
            {"c100":{"IND_OPER":"0","IND_EMIT":"1","COD_MOD":"55",
                     "NUM_DOC":"329","VL_DOC":"37049.16","VL_ICMS":"0.00",
                     "VL_MERC":"37049.16"},
             "c170":[{"NUM_ITEM":"1","COD_ITEM":"CAP-001","QTD":"12",
                      "UNID":"UNID","VL_ITEM":"788.28","CFOP":"2152"}],
             "c190":[{"CST_ICMS":"041","CFOP":"2152","ALIQ_ICMS":"0",
                      "VL_OPR":"37049.16","VL_ICMS":"0.00"}]},
            {"c100":{"IND_OPER":"1","IND_EMIT":"0","COD_MOD":"55",
                     "NUM_DOC":"127","VL_DOC":"129.99","VL_ICMS":"15.60"},
             "c170":[],"c190":[{"CST_ICMS":"000","CFOP":"6106",
                   "ALIQ_ICMS":"12","VL_OPR":"129.99","VL_ICMS":"15.60"}]},
        ],
        "transportes_d100":[
            {"d100":{"IND_OPER":"0","IND_EMIT":"1","COD_MOD":"57",
                     "NUM_DOC":"177224433","DT_A_P":"25112026",
                     "VL_DOC":"26.05","VL_ICMS":"REVISAR_CREDITO"},
             "d190":[{"CST_ICMS":"REVISAR_ORIGEM","CFOP":"2353",
                      "VL_OPR":"26.05","VL_ICMS":"REVISAR_CREDITO"}]},
        ],
        "diagnostico_fechamento":{"qtd_bloqueios":15,
              "pendencias":[{"codigo":"CTE_CREDITO_EM_ANALISE"}]},
    }


def test_txt_rascunho_blocos_presentes_e_fechamentos_parciais():
    texto = montar_rascunho_txt(previa())
    assert texto.startswith("# FISCALPRO - RASCUNHO TECNICO")
    assert "# ATENCAO: NAO E UM SPED COMPLETO" in texto
    assert "|0000|020||01112026|30112026|" in texto
    assert "|0001|0|" in texto
    assert "|0190|UNID|UNIDADE|" in texto
    assert "|0200|CAP-001|" in texto
    assert texto.count("|C100|") == 2
    assert texto.count("|C170|") == 1
    assert texto.count("|C190|") == 2
    assert texto.count("|D100|") == 1
    assert "|D190|" in texto
    assert "|C990|7|" in texto
    assert "|D990|4|" in texto
    assert "|REVISAR_CREDITO|" not in texto
    assert "|REVISAR_ORIGEM|" not in texto
    assert "|E110|" in texto and "|E990|4|" in texto
    assert "RASCUNHO" in texto
    assert "|9999|" not in texto
    assert "15" in texto


def test_txt_rascunho_nunca_aceita_apto_gerar_txt_true():
    p = previa()
    p["apto_gerar_txt"] = True
    with pytest.raises(ValueError, match="nao transmissivel"):
        montar_rascunho_txt(p)


def test_rascunho_nao_pode_ser_salvo_com_nome_ambiguous(tmp_path: Path):
    with pytest.raises(ValueError, match="NAO_TRANSMITIR"):
        salvar_rascunho_txt(previa(), tmp_path / "SPED_FINAL.txt")
    with pytest.raises(ValueError, match=".txt"):
        salvar_rascunho_txt(previa(), tmp_path / "PREVIA_NAO_TRANSMITIR.json")
    saida = salvar_rascunho_txt(
        previa(), tmp_path / "RASCUNHO_NAO_TRANSMITIR.txt"
    )
    assert saida.exists()
    assert saida.read_text(encoding="utf-8").startswith("# FISCALPRO")


def test_rascunho_nao_inventa_icms_a_recolher():
    p = previa()
    p["transportes_d100"][0]["d100"]["VL_ICMS"] = "REVISAR_CREDITO"
    texto = montar_rascunho_txt(p)
    assert "E110" in texto  # apenas no aviso
    assert "|E110|" in texto and "|E990|4|" in texto
    assert "RASCUNHO" in texto
    assert "26,05" in texto
    assert "|15,60|" in texto


def test_cadastro_de_outra_empresa_rejeitado():
    p = previa()
    p["cadastro_preliminar"]["cnpj_empresa"] = "99999999000199"
    with pytest.raises(ValueError, match="CNPJ"):
        montar_rascunho_txt(p)


def test_aliquota_d190_formatada_com_virgula():
    p = previa()
    p["transportes_d100"][0]["d190"][0]["ALIQ_ICMS"] = "12.00"
    texto = montar_rascunho_txt(p)
    linha = next(x for x in texto.splitlines() if x.startswith("|D190|"))
    assert "|2353|12|" in linha or "|2353|12,00|" in linha
    assert "12.00" not in linha


def test_diagnostico_campos_pendentes_cte_sem_supor_zeros():
    from src.sped.gerador_xml_txt_rascunho import diagnosticar_campos_txt_rascunho
    p = previa()
    d = diagnosticar_campos_txt_rascunho(p)
    assert d["apto_pva"] is False
    assert d["campos_a_conferir"]["0000.COD_FIN"] == 1
    assert d["campos_a_conferir"]["D100.TP_CTE"] == 1
    assert d["campos_a_conferir"]["D100.COD_MUN_ORIG"] == 1
    assert d["campos_a_conferir"]["D190.CST_ICMS"] == 1
    assert d["campos_a_conferir"]["D190.VL_ICMS"] == 1
    texto = montar_rascunho_txt(p)
    assert "# - D190.CST_ICMS: 1 registro(s) pendente(s)" in texto
    assert "|E110|" in texto and "|E990|4|" in texto
    assert "RASCUNHO" in texto


def test_diagnostico_nao_aponta_municipios_cte_preenchidos():
    from src.sped.gerador_xml_txt_rascunho import diagnosticar_campos_txt_rascunho
    p = previa()
    p["transportes_d100"][0]["d100"].update({
        "TP_CTE": "0", "COD_MUN_ORIG": "3509205", "COD_MUN_DEST": "3550308"
    })
    d = diagnosticar_campos_txt_rascunho(p)
    assert "D100.TP_CTE" not in d["campos_a_conferir"]
    assert "D100.COD_MUN_ORIG" not in d["campos_a_conferir"]
    assert "D100.COD_MUN_DEST" not in d["campos_a_conferir"]
    assert d["campos_a_conferir"]["D190.CST_ICMS"] == 1


def test_pis_cofins_c100_c170_somente_na_previa_nao_no_txt():
    p = previa()
    p["documentos"][1]["c100"].update({
        "VL_PIS": "1.76", "VL_COFINS": "8.10",
        "VL_PIS_ST": "0.00", "VL_COFINS_ST": "0.00",
    })
    p["documentos"][0]["c170"][0].update({
        "CST_PIS": "01", "VL_BC_PIS": "788.28", "VL_PIS": "13.01",
        "CST_COFINS": "01", "VL_BC_COFINS": "788.28", "VL_COFINS": "60.06",
    })
    texto = montar_rascunho_txt(p)
    linha_c100 = next(x for x in texto.splitlines() if x.startswith("|C100|1|"))
    linha_c170 = next(x for x in texto.splitlines() if x.startswith("|C170|"))
    # O leiaute preserva os campos, mas os deixa vazios na EFD-ICMS/IPI.
    assert linha_c100.split("|")[-5:-1] == ["", "", "", ""]
    assert "13,01" not in linha_c170 and "60,06" not in linha_c170
    assert p["documentos"][1]["c100"]["VL_PIS"] == "1.76"
    assert p["documentos"][0]["c170"][0]["VL_COFINS"] == "60.06"


def test_prechecagem_conta_vl_red_bc_somente_com_cst_reducao():
    from src.sped.gerador_xml_txt_rascunho import diagnosticar_campos_txt_rascunho
    dados = previa()
    diagnostico = diagnosticar_campos_txt_rascunho(dados)
    assert diagnostico["campos_a_conferir"]["C190.VL_RED_BC"] == 2
    assert diagnostico["campos_a_conferir"]["D190.VL_RED_BC"] == 1
    assert diagnostico["apto_pva"] is False
    dados["transportes_d100"][0]["d190"][0]["CST_ICMS"] = "020"
    reduzido = diagnosticar_campos_txt_rascunho(dados)
    assert reduzido["campos_a_conferir"]["D190.VL_RED_BC"] == 1


def test_d190_sem_credito_nao_exige_reducao_sem_cst_020_070():
    from src.sped.gerador_xml_txt_rascunho import diagnosticar_campos_txt_rascunho
    p = previa()
    transporte = p["transportes_d100"][0]
    transporte["tratamento_credito"] = "SEM_CREDITO"
    transporte["d100"].update({"VL_BC_ICMS": "", "VL_ICMS": ""})
    transporte["d190"][0].update({
        "CST_ICMS": "090", "ALIQ_ICMS": "", "VL_BC_ICMS": "",
        "VL_ICMS": "", "VL_RED_BC": "",
    })
    diag = diagnosticar_campos_txt_rascunho(p)
    assert "D190.ALIQ_ICMS" not in diag["campos_a_conferir"]
    for campo in ("D190.VL_BC_ICMS", "D190.VL_ICMS", "D190.VL_RED_BC"):
        assert diag["campos_a_conferir"][campo] == 1
    assert diag["apto_pva"] is False
    transporte["d190"][0]["CST_ICMS"] = "020"
    reduzido = diagnosticar_campos_txt_rascunho(p)
    assert reduzido["campos_a_conferir"]["D190.VL_RED_BC"] == 1


def test_cod_fin_original_declarado_somente_na_competencia():
    from src.sped.gerador_xml_apuracao import ConfirmacoesICMSXML
    from src.sped.gerador_xml_txt_rascunho import diagnosticar_campos_txt_rascunho
    p = previa()
    confirmacao = ConfirmacoesICMSXML(CNPJ, "11/2026")
    confirmacao.confirmar_finalidade_efd("0")
    p["confirmacoes_apuracao"] = confirmacao.como_dict()
    txt = montar_rascunho_txt(p)
    assert "|0000|020|0|01112026|30112026|" in txt
    assert "0000.COD_FIN" not in diagnosticar_campos_txt_rascunho(p)["campos_a_conferir"]
    assert "|9999|" not in txt
    assert "NAO TRANSMITIR" in txt


def test_cod_fin_novembro_nao_e_inferido_da_entrega_de_outubro():
    from src.sped.gerador_xml_apuracao import ConfirmacoesICMSXML, obter_cod_fin_efd_confirmado
    anterior = ConfirmacoesICMSXML(CNPJ, "10/2026")
    anterior.confirmar_finalidade_efd("0")
    with pytest.raises(ValueError, match="outro CNPJ ou competencia"):
        obter_cod_fin_efd_confirmado(
            anterior.como_dict(), cnpj=CNPJ, competencia="11/2026",
        )
    novo = ConfirmacoesICMSXML(CNPJ, "11/2026")
    assert obter_cod_fin_efd_confirmado(
        novo.como_dict(), cnpj=CNPJ, competencia="11/2026",
    ) == ""
    with pytest.raises(ValueError, match="EFD anterior recepcionada"):
        novo.confirmar_finalidade_efd("1")


def test_diagnostico_expoe_pendencias_analiticas_sem_apropriar_credito():
    from src.sped.gerador_xml_txt_rascunho import diagnosticar_campos_txt_rascunho

    p = previa()
    relatorio = diagnosticar_campos_txt_rascunho(p)
    detalhes = relatorio["detalhes_analiticos"]
    assert isinstance(detalhes, list)
    assert any(x["registro"] == "D190" and x["campo"] == "CST_ICMS" for x in detalhes)
    assert all(x["motivo"] in {"NAO_INFORMADO_OU_EM_REVISAO", "OBRIGATORIO_PVA_NAO_INFORMADO"} for x in detalhes)
    assert relatorio["apto_pva"] is False


def test_pva_campos_obrigatorios_documentados_por_grupo_sem_zeros():
    from src.sped.gerador_xml_txt_rascunho import diagnosticar_campos_txt_rascunho
    p = previa()
    relatorio = diagnosticar_campos_txt_rascunho(p)
    faltantes = relatorio["campos_a_conferir"]
    assert faltantes["0150.END"] == 1
    assert faltantes["C100.IND_PGTO"] == 2
    assert faltantes["C100.IND_FRT"] == 2
    assert faltantes["D100.IND_FRT"] == 1
    assert p["documentos"][0]["c100"].get("IND_PGTO") is None
    assert p["transportes_d100"][0]["d100"].get("IND_FRT") is None
    p["participantes_0150"][0]["END"] = "RUA DOCUMENTADA"
    p["documentos"][0]["c100"].update(IND_PGTO="0", IND_FRT="9")
    p["transportes_d100"][0]["d100"]["IND_FRT"] = "0"
    campos = diagnosticar_campos_txt_rascunho(p)["campos_a_conferir"]
    assert "0150.END" not in campos
    assert campos["C100.IND_PGTO"] == 1
    assert campos["C100.IND_FRT"] == 1
    assert "D100.IND_FRT" not in campos


def test_pva_omite_cadastros_sem_referencia_sem_apagar_json():
    from copy import deepcopy
    p = previa()
    p["participantes_0150"].append({
        "COD_PART": "99999999000191", "NOME": "NAO REFERENCIADO",
        "COD_PAIS": "1058", "CNPJ": "99999999000191",
    })
    p["produtos_0200"].append({
        "COD_ITEM": "SEM-REFERENCIA", "DESCR_ITEM": "NAO EXPORTAR",
        "UNID_INV": "UNID", "TIPO_ITEM": "00",
    })
    # O cadastro 0150 so deve ser exportado se COD_PART for realmente
    # referenciado por um C100 ou D100. A amostra nao traz COD_PART.
    p["documentos"][0]["c100"]["COD_PART"] = "11111111000191"
    original = deepcopy(p)
    texto = montar_rascunho_txt(p)
    assert texto.count("|0150|") == 1
    assert "|0150|99999999000191|" not in texto
    assert texto.count("|0200|") == 1
    assert "|0200|SEM-REFERENCIA|" not in texto
    assert p == original


def test_pva_nao_exporta_0200_se_unico_c170_foi_suprimido():
    p = previa()
    p["documentos"][0]["c100"]["IND_EMIT"] = "0"
    texto = montar_rascunho_txt(p)
    assert "|C170|" not in texto
    assert "|0200|CAP-001|" not in texto
    assert p["produtos_0200"][0]["COD_ITEM"] == "CAP-001"


def test_pva_omite_0190_se_unidade_nao_referenciada():
    from copy import deepcopy
    p = previa()
    p["documentos"][0]["c100"]["IND_EMIT"] = "0"
    original = deepcopy(p)
    texto = montar_rascunho_txt(p)
    assert "|0190|UNID|UNIDADE|" not in texto
    assert "|0200|CAP-001|" not in texto
    assert p == original


def test_pva_mantem_0190_quando_referenciada_por_c170():
    p = previa()
    p["produtos_0200"] = []
    texto = montar_rascunho_txt(p)
    assert "|0190|UNID|UNIDADE|" in texto
    assert "|0200|" not in texto


def test_pva_nao_exporta_c170_da_nfe_saida_emissao_propria():
    p = previa()
    p["documentos"][1]["c170"] = [{
        "NUM_ITEM": "1", "COD_ITEM": "CAP-001", "QTD": "1",
        "UNID": "UNID", "VL_ITEM": "129.99", "CFOP": "6106",
    }]
    texto = montar_rascunho_txt(p)
    assert texto.count("|C100|") == 2
    assert texto.count("|C190|") == 2
    assert texto.count("|C170|") == 1  # So o C170 de entrada permanece.
    assert p["documentos"][1]["c170"][0]["COD_ITEM"] == "CAP-001"


def test_pva_suprime_c170_de_entrada_emitida_pelo_proprio():
    p = previa()
    p["documentos"][0]["c100"]["IND_EMIT"] = "0"
    texto = montar_rascunho_txt(p)
    # PVA 12/2026: emissao propria modelo 55 nao recebe C170
    # sem filhos especiais, inclusive em devolucao/retorno de entrada.
    assert texto.count("|C170|") == 0
    assert p["documentos"][0]["c170"][0]["COD_ITEM"] == "CAP-001"


def test_pva_suprime_c170_proprio_sem_alterar_entrada_terceiro():
    p = previa()
    p["documentos"][1]["c170"] = [{
        "NUM_ITEM": "1", "COD_ITEM": "CAP-001", "QTD": "1",
        "UNID": "UNID", "VL_ITEM": "129.99",
    }]
    assert montar_rascunho_txt(p).count("|C170|") == 1
    p["documentos"][0]["c100"]["IND_EMIT"] = "0"
    assert montar_rascunho_txt(p).count("|C170|") == 0
