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

def test_integracao_previa_difal_danfe_159_sintetica(tmp_path):
    from src.sped.gerador_xml_previa import montar_previa_sped_xml
    chave = CHAVE
    xml = f"""<nfeProc><NFe><infNFe Id="NFe{chave}">
      <ide><mod>55</mod><serie>2</serie><nNF>159</nNF><tpNF>1</tpNF><idDest>2</idDest>
      <indFinal>1</indFinal>
      <dhEmi>2026-11-29T15:25:36-03:00</dhEmi></ide>
      <emit><CNPJ>{CNPJ}</CNPJ><enderEmit><UF>SP</UF></enderEmit></emit>
      <dest><CPF>16095683700</CPF><indIEDest>9</indIEDest><enderDest><UF>RJ</UF></enderDest></dest>
      <det nItem="1"><prod><cProd>CAP-490PT</cProd><CFOP>6106</CFOP><vProd>129.99</vProd></prod>
      <imposto><ICMS><ICMS00><orig>0</orig><CST>00</CST><pICMS>12</pICMS>
      <vBC>129.99</vBC><vICMS>15.60</vICMS></ICMS00></ICMS>
      <ICMSUFDest><vFCPUFDest>0.00</vFCPUFDest><vICMSUFDest>10.40</vICMSUFDest>
      <vICMSUFRemet>0.00</vICMSUFRemet></ICMSUFDest></imposto></det>
      <total><ICMSTot><vProd>129.99</vProd><vNF>129.99</vNF><vBC>129.99</vBC>
      <vICMS>15.60</vICMS><vFCPUFDest>0.00</vFCPUFDest>
      <vICMSUFDest>10.40</vICMSUFDest><vICMSUFRemet>0.00</vICMSUFRemet>
      </ICMSTot></total></infNFe></NFe><protNFe><infProt><cStat>100</cStat></infProt></protNFe></nfeProc>"""
    (tmp_path / "nfe159.xml").write_text(xml, encoding="utf-8")
    p = montar_previa_sped_xml([tmp_path], CNPJ, "11/2026", "SP")
    assert len(p.triagem_difal_nfe) == 1
    assert p.triagem_difal_nfe[0]["c101_candidato"]["VL_ICMS_UF_DEST"] == "10.40"
    assert p.resumo_difal_nfe["por_uf"]["RJ"]["difal_xml_informado"] == "10.40"
    assert p.resumo["icms_destacado_saidas_xml"] == "15.60"
    assert p.resumo["icms_a_recolher"] is None
    assert p.apto_gerar_txt is False
    assert '"triagem_difal_nfe"' in p.salvar_json(tmp_path / "previa.json").read_text(encoding="utf-8")


def test_indiedest_nao_pode_ser_lido_de_ide(tmp_path):
    """Regressao da triagem: dest/indIEDest e obrigatorio, ide nao substitui."""
    from src.sped.gerador_xml_previa import montar_previa_sped_xml
    chave = CHAVE
    # Reutiliza estrutura representativa da NF-e com indicador erroneamente
    # posicionado em ide; precisa continuar pendente, sem C101 candidato.
    xml = f"""<nfeProc><NFe><infNFe Id="NFe{chave}">
    <ide><mod>55</mod><serie>2</serie><nNF>159</nNF><tpNF>1</tpNF><idDest>2</idDest>
    <indFinal>1</indFinal><indIEDest>9</indIEDest>
    <dhEmi>2026-11-29T15:25:36-03:00</dhEmi></ide>
    <emit><CNPJ>{CNPJ}</CNPJ><enderEmit><UF>SP</UF></enderEmit></emit>
    <dest><CPF>16095683700</CPF><enderDest><UF>RJ</UF></enderDest></dest>
    <det nItem="1"><prod><cProd>CAP-490PT</cProd><CFOP>6106</CFOP><vProd>129.99</vProd></prod>
    <imposto><ICMS><ICMS00><orig>0</orig><CST>00</CST><vBC>129.99</vBC>
    <pICMS>12</pICMS><vICMS>15.60</vICMS></ICMS00></ICMS></imposto></det>
    <total><ICMSTot><vProd>129.99</vProd><vNF>129.99</vNF>
    <vFCPUFDest>0.00</vFCPUFDest><vICMSUFDest>10.40</vICMSUFDest>
    <vICMSUFRemet>0.00</vICMSUFRemet></ICMSTot></total>
    </infNFe></NFe><protNFe><infProt><cStat>100</cStat></infProt></protNFe></nfeProc>"""
    (tmp_path / "nfe.xml").write_text(xml, encoding="utf-8")
    previa = montar_previa_sped_xml([tmp_path], CNPJ, "11/2026", "SP")
    assert len(previa.triagem_difal_nfe) == 1
    assert previa.triagem_difal_nfe[0]["status"] == "REVISAR_INDICADORES_DESTINATARIO"
    assert previa.triagem_difal_nfe[0]["c101_candidato"] is None


def test_pre_apuracao_por_uf_nao_cria_registros_e300_e310():
    from src.sped.gerador_xml_difal import (
        preparar_memoria_e300_e310_por_uf, formatar_checklist_e300_e310,
    )
    nf = analisar()
    memoria = preparar_memoria_e300_e310_por_uf([nf], uf_origem="SP")
    assert memoria["uf_origem"] == "SP"
    assert memoria["total_difal_documental"] == "10.40"
    assert memoria["ufs_destino"]["RJ"]["difal_documental"] == "10.40"
    assert memoria["ufs_destino"]["RJ"]["vl_recol_difal"] is None
    assert memoria["total_recolher"] is None
    assert memoria["e300_e310_prontos"] is False
    assert memoria["e316_pronto"] is False
    texto = formatar_checklist_e300_e310(memoria)
    assert "UF de origem: SP" in texto
    assert "R$ 10,40" in texto
    assert "TOTAL A RECOLHER: INDEFINIDO" in texto
    assert "NAO TRANSMITIR" in texto


def test_c101_candidato_inserido_no_txt_apenas_para_conferencia(tmp_path):
    from src.sped.gerador_xml_txt_rascunho import montar_rascunho_txt
    from src.sped.gerador_xml_previa import montar_previa_sped_xml
    chave = CHAVE
    xml = f"""<nfeProc><NFe><infNFe Id="NFe{chave}">
    <ide><mod>55</mod><serie>2</serie><nNF>159</nNF><tpNF>1</tpNF><idDest>2</idDest>
    <indFinal>1</indFinal><dhEmi>2026-11-29T15:25:36-03:00</dhEmi></ide>
    <emit><CNPJ>{CNPJ}</CNPJ><enderEmit><UF>SP</UF></enderEmit></emit>
    <dest><CPF>16095683700</CPF><indIEDest>9</indIEDest><enderDest><UF>RJ</UF></enderDest></dest>
    <det nItem="1"><prod><cProd>CAP-490PT</cProd><CFOP>6106</CFOP><vProd>129.99</vProd></prod>
    <imposto><ICMS><ICMS00><orig>0</orig><CST>00</CST><vBC>129.99</vBC>
    <pICMS>12</pICMS><vICMS>15.60</vICMS></ICMS00></ICMS></imposto></det>
    <total><ICMSTot><vProd>129.99</vProd><vNF>129.99</vNF>
    <vBC>129.99</vBC><vICMS>15.60</vICMS>
    <vICMSUFDest>10.40</vICMSUFDest><vFCPUFDest>0.00</vFCPUFDest>
    <vICMSUFRemet>0.00</vICMSUFRemet></ICMSTot></total>
    </infNFe></NFe><protNFe><infProt><cStat>100</cStat></infProt></protNFe></nfeProc>"""
    (tmp_path / "nf.xml").write_text(xml, encoding="utf-8")
    previa = montar_previa_sped_xml([tmp_path], CNPJ, "11/2026", "SP")
    assert previa.documentos[0].c101_candidato == {
        "VL_FCP_UF_DEST": "0.00", "VL_ICMS_UF_DEST": "10.40", "VL_ICMS_UF_REM": "0.00"
    }
    saida = montar_rascunho_txt(previa)
    linhas = [l for l in saida.splitlines() if l.startswith("|")]
    pos_c100 = next(i for i, linha in enumerate(linhas) if linha.startswith("|C100|"))
    assert linhas[pos_c100 + 1] == "|C101|0,00|10,40|0,00|"
    assert "NAO TRANSMITIR" in saida
    assert "|E300|" not in saida
    assert "|E310|" not in saida


def test_c101_ausente_quando_destinatario_nao_identificado(tmp_path):
    from src.sped.gerador_xml_txt_rascunho import montar_rascunho_txt
    documento = {
        "c100": {"IND_OPER": "1", "IND_EMIT": "0", "NUM_DOC": "159"},
        "c101_candidato": None,
        "c170": [], "c190": [],
    }
    # O diagnostico TXT nao exige NF-e completa em modo experimental.
    arquivo = {
        "tipo": "PREVIA_NAO_TRANSMITIR", "cnpj": CNPJ,
        "competencia": "11/2026", "uf": "SP",
        "apto_gerar_txt": False, "documentos": [documento],
        "transportes_d100": [],
        "confirmacoes_apuracao": {},
        "cadastro_preliminar": {},
    }
    texto = montar_rascunho_txt(arquivo)
    assert "|C101|" not in texto
