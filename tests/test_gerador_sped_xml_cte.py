"""CT-e modelo 57: tomador e D100/D190 da EFD em fase de previa."""
from pathlib import Path
from zipfile import ZipFile

from src.sped.gerador_xml_inventario import inventariar_xmls
from src.sped.gerador_xml_previa import montar_previa_sped_xml

EMPRESA = "68119724000273"
CHAVE_CTE = "35261103007331007405570011772244331890431970"
CHAVE_NFE = "35261168119724000273550020000001271456130194"


def cte_xml(chave=CHAVE_CTE, chave_nfe=CHAVE_NFE, rem=EMPRESA, dest="09043269697", toma="0"):
    return f"""<cteProc><CTe><infCte Id="CTe{chave}">
        <ide><mod>57</mod><serie>1</serie><nCT>177224433</nCT>
        <dhEmi>2026-11-25T12:05:09-03:00</dhEmi><CFOP>6353</CFOP>
        <UFIni>SP</UFIni><UFFim>MG</UFFim><toma3><toma>{toma}</toma></toma3></ide>
        <emit><CNPJ>03007331007405</CNPJ><enderEmit><UF>SP</UF></enderEmit></emit>
        <rem><CNPJ>{rem}</CNPJ><enderReme><UF>SP</UF></enderReme></rem>
        <dest><CPF>{dest}</CPF><enderDest><UF>MG</UF></enderDest></dest>
        <vPrest><vTPrest>26.05</vTPrest><vRec>26.05</vRec></vPrest>
        <imp><ICMS><ICMS00><CST>00</CST><vBC>26.05</vBC>
        <pICMS>12.00</pICMS><vICMS>3.13</vICMS></ICMS00></ICMS></imp>
        <infCTeNorm><infDoc><infNFe><chave>{chave_nfe}</chave></infNFe></infDoc></infCTeNorm>
        </infCte></CTe>
        <protCTe><infProt><chCTe>{chave}</chCTe><cStat>100</cStat></infProt></protCTe>
    """.encode() + b"</cteProc>"


def nfe_saida(chave=CHAVE_NFE):
    return f"""<nfeProc><NFe><infNFe Id="NFe{chave}">
    <ide><mod>55</mod><serie>2</serie><nNF>127</nNF>
    <dhEmi>2026-11-25T10:00:00-03:00</dhEmi></ide>
    <emit><CNPJ>{EMPRESA}</CNPJ><enderEmit><UF>SP</UF></enderEmit></emit>
    <dest><CPF>09043269697</CPF><enderDest><UF>MG</UF></enderDest></dest>
    <det nItem="1"><prod><cProd>ITEM1</cProd><CFOP>6106</CFOP>
    <vProd>129.99</vProd></prod><imposto><ICMS>
    <ICMS00><orig>0</orig><CST>00</CST><pICMS>12</pICMS>
    <vBC>129.99</vBC><vICMS>15.60</vICMS></ICMS00>
    </ICMS></imposto></det>
    <total><ICMSTot><vNF>129.99</vNF><vProd>129.99</vProd><vICMS>15.60</vICMS>
    </ICMSTot></total></infNFe></NFe>
    <protNFe><infProt><cStat>100</cStat></infProt></protNFe></nfeProc>""".encode()


def test_cte_tomador_remetente_mas_nao_destinatario(tmp_path: Path):
    (tmp_path / "frete.xml").write_bytes(cte_xml())
    inv = inventariar_xmls([tmp_path], EMPRESA, "11/2026", uf_estabelecimento="SP")
    assert len(inv.documentos) == 1
    doc = inv.documentos[0]
    assert doc.modelo == "57"
    assert doc.direcao == "ENTRADA"
    assert doc.tomador_papel == "rem"
    assert doc.tomador_cnpj == EMPRESA
    assert doc.uf_inicio_prestacao == "SP"
    assert doc.uf_fim_prestacao == "MG"


def test_cte_destinatario_da_carga_nao_e_tomador(tmp_path: Path):
    (tmp_path / "frete.xml").write_bytes(cte_xml(rem="11111111000111"))
    inv = inventariar_xmls([tmp_path], EMPRESA, "11/2026", uf_estabelecimento="SP")
    assert not inv.documentos
    assert any("tomador" in p for p in inv.pendencias)


def test_cte_previa_d100_d190_e_cruzamento_nfe(tmp_path: Path):
    (tmp_path / "frete.xml").write_bytes(cte_xml())
    with ZipFile(tmp_path / "notas.zip", "w") as pacote:
        pacote.writestr("saida.xml", nfe_saida())
    res = montar_previa_sped_xml([tmp_path], EMPRESA, "11/2026", "SP")
    assert len(res.transportes_d100) == 1
    reg = res.transportes_d100[0]
    assert reg.d100["IND_OPER"] == "0"
    assert reg.d100["CHV_CTE"] == CHAVE_CTE
    assert reg.d100["VL_DOC"] == "26.05"
    assert reg.d100["IND_FRT"] == "1"  # Tomador remetente comprovado
    assert reg.d100["VL_ICMS"] == "REVISAR_CREDITO"
    assert reg.d190[0]["CFOP"] == "2353"
    assert reg.icms_destacado_xml == "3.13"
    assert reg.nfe_referenciadas == [CHAVE_NFE]
    conc = res.conciliacao_cte
    assert conc["qtd_ctes"] == 1
    assert conc["qtd_nfes_com_cte_no_lote"] == 1
    assert conc["nfes_sem_cte_correspondente_no_lote"] == []
    assert res.resumo["quantidades_por_registro_previa"]["D100"] == 1
    assert res.resumo["quantidades_por_registro_previa"]["D190"] == 1
    assert res.apto_gerar_txt is False


def test_cte_refere_nfe_ausente_do_lote(tmp_path: Path):
    (tmp_path / "frete.xml").write_bytes(cte_xml())
    res = montar_previa_sped_xml([tmp_path], EMPRESA, "11/2026", "SP")
    assert res.conciliacao_cte["nfes_referenciadas_no_cte_fora_lote"] == [CHAVE_NFE]
    assert res.resumo["credito_aproveitavel"] is None


def test_nfe_sem_cte_no_lote_e_pendencia_quando_ha_cte(tmp_path: Path):
    (tmp_path / "frete.xml").write_bytes(cte_xml())
    outra = "35261168119724000273550020000001591442085802"
    (tmp_path / "saida.xml").write_bytes(nfe_saida(outra))
    res = montar_previa_sped_xml([tmp_path], EMPRESA, "11/2026", "SP")
    assert res.conciliacao_cte["nfes_sem_cte_correspondente_no_lote"] == [outra]
    assert any(outra in p and "sem CT-e" in p for p in res.pendencias)


def test_prestador_cte_entra_no_cadastro_0150(tmp_path: Path):
    # CT-e sintetico com dados de transportadora sem dados privados do cliente.
    xml = cte_xml().replace(
        b"<emit><CNPJ>03007331007405</CNPJ><enderEmit><UF>SP</UF></enderEmit></emit>",
        b"<emit><CNPJ>03007331007405</CNPJ><xNome>TRANSPORTADORA TESTE</xNome>"
        b"<IE>123456789</IE><enderEmit><UF>SP</UF><cMun>3550308</cMun>"
        b"<cPais>1058</cPais></enderEmit></emit>"
    )
    (tmp_path / "frete.xml").write_bytes(xml)
    res = montar_previa_sped_xml([tmp_path], EMPRESA, "11/2026", "SP")
    participantes = {
        x["COD_PART"]: x for x in res.participantes_0150
    }
    assert "03007331007405" in participantes
    assert participantes["03007331007405"]["NOME"] == "TRANSPORTADORA TESTE"
    assert participantes["03007331007405"]["COD_MUN"] == "3550308"
    assert res.transportes_d100[0].prestador_0150["COD_PART"] == "03007331007405"


def test_cte_sem_credito_preserva_destaque_xml_e_nao_apropria(tmp_path: Path):
    (tmp_path / "frete.xml").write_bytes(cte_xml())
    res = montar_previa_sped_xml(
        [tmp_path], EMPRESA, "11/2026", "SP",
        creditos_cte_classificados={CHAVE_CTE: "SEM_CREDITO"},
    )
    doc = res.transportes_d100[0]
    assert doc.tratamento_credito == "SEM_CREDITO"
    assert doc.icms_destacado_xml == "3.13"
    assert doc.d100["VL_ICMS"] == ""
    assert doc.d100["VL_BC_ICMS"] == ""
    assert doc.d190[0]["VL_ICMS"] == ""
    assert doc.d190[0]["VL_BC_ICMS"] == ""
    assert doc.d190[0]["ALIQ_ICMS"] == ""
    assert doc.d190[0]["ICMS_DESTACADO_XML"] == "3.13"
    assert res.apto_gerar_txt is False
    from src.sped.gerador_xml_fechamento import diagnosticar_pre_fechamento
    diagnostico = diagnosticar_pre_fechamento(res)
    assert "CTE_CREDITO_NAO_CLASSIFICADO" not in {p.codigo for p in diagnostico.pendencias}
    assert not diagnostico.pronto_para_txt


def test_cte_credito_em_analise_permanece_bloqueado(tmp_path: Path):
    (tmp_path / "frete.xml").write_bytes(cte_xml())
    res = montar_previa_sped_xml(
        [tmp_path], EMPRESA, "11/2026", "SP",
        creditos_cte_classificados={CHAVE_CTE: "CREDITO_A_CONFERIR"},
    )
    from src.sped.gerador_xml_fechamento import diagnosticar_pre_fechamento
    diag = diagnosticar_pre_fechamento(res)
    assert "CTE_CREDITO_EM_ANALISE" in {p.codigo for p in diag.pendencias}
    assert res.transportes_d100[0].d100["VL_ICMS"] == "REVISAR_CREDITO"


def test_cte_data_aquisicao_confirmada_elimina_so_pendencia_data(tmp_path: Path):
    (tmp_path / "frete.xml").write_bytes(cte_xml())
    res = montar_previa_sped_xml(
        [tmp_path], EMPRESA, "11/2026", "SP",
        datas_entrada_confirmadas={CHAVE_CTE: "27/11/2026"},
    )
    assert res.transportes_d100[0].d100["DT_A_P"] == "27112026"
    from src.sped.gerador_xml_fechamento import diagnosticar_pre_fechamento
    diag = diagnosticar_pre_fechamento(res)
    codigos = {p.codigo for p in diag.pendencias}
    assert "CTE_SEM_DATA" not in codigos
    assert "CTE_CREDITO_NAO_CLASSIFICADO" in codigos


def test_cte_classificacao_invalida_rejeitada_sem_apropriacao(tmp_path: Path):
    (tmp_path / "frete.xml").write_bytes(cte_xml())
    res = montar_previa_sped_xml(
        [tmp_path], EMPRESA, "11/2026", "SP",
        creditos_cte_classificados={CHAVE_CTE: "CREDITO_AUTOMATICO"},
    )
    assert not res.transportes_d100
    assert any("falha na previa CT-e" in p for p in res.pendencias)
    assert not res.apto_gerar_txt


def test_triagem_credito_potencial_sem_apropriacao(tmp_path: Path):
    (tmp_path / "frete.xml").write_bytes(cte_xml())
    (tmp_path / "saida.xml").write_bytes(nfe_saida())
    res = montar_previa_sped_xml([tmp_path], EMPRESA, "11/2026", "SP")
    assert len(res.triagem_creditos_cte) == 1
    triagem = res.triagem_creditos_cte[0]
    assert triagem["situacao"] == "POTENCIAL_CONDICIONADO"
    assert triagem["credito_potencial"] == "3.13"
    assert triagem["credito_apropriado"] is None
    assert res.resumo_creditos_cte["credito_apropriado"] is None
    assert res.resumo_creditos_cte["credito_potencial_condicionado"] == "3.13"
    assert res.apto_gerar_txt is False


def test_triagem_nao_estima_credito_se_nfe_falta(tmp_path: Path):
    (tmp_path / "frete.xml").write_bytes(cte_xml())
    res = montar_previa_sped_xml([tmp_path], EMPRESA, "11/2026", "SP")
    triagem = res.triagem_creditos_cte[0]
    assert triagem["credito_potencial"] is None
    assert res.resumo_creditos_cte["credito_potencial_condicionado"] == "0.00"
    assert res.resumo_creditos_cte["credito_apropriado"] is None


def test_sem_credito_declarado_nao_exibe_potencial(tmp_path: Path):
    (tmp_path / "frete.xml").write_bytes(cte_xml())
    (tmp_path / "saida.xml").write_bytes(nfe_saida())
    res = montar_previa_sped_xml(
        [tmp_path], EMPRESA, "11/2026", "SP",
        creditos_cte_classificados={CHAVE_CTE: "SEM_CREDITO"},
    )
    triagem = res.triagem_creditos_cte[0]
    assert triagem["situacao"] == "SEM_CREDITO_DECLARADO"
    assert triagem["credito_potencial"] is None
    assert triagem["credito_apropriado"] is None
    assert res.resumo_creditos_cte["icms_destacado_xml"] == "3.13"


def test_desconto_frete_nos_repasses_e_somente_declaracao(tmp_path: Path):
    (tmp_path / "frete.xml").write_bytes(cte_xml())
    (tmp_path / "saida.xml").write_bytes(nfe_saida())
    res = montar_previa_sped_xml(
        [tmp_path], EMPRESA, "11/2026", "SP",
        custeio_frete_cte_declarado={CHAVE_CTE: "DESCONTO_REPASSE_DECLARADO"},
    )
    triagem = res.triagem_creditos_cte[0]
    assert triagem["custeio_frete"] == "DESCONTO_REPASSE_DECLARADO"
    assert triagem["situacao"] == "POTENCIAL_CONDICIONADO"
    assert triagem["credito_potencial"] == "3.13"
    assert triagem["credito_apropriado"] is None
    assert any("extrato" in p.lower() for p in triagem["verificacoes_pendentes"])
    assert res.resumo_creditos_cte["qtd_custeio_desconto_repasses_declarado"] == 1
    assert res.apto_gerar_txt is False


def test_aviso_data_cte_some_apos_confirmacao(tmp_path: Path):
    (tmp_path / "frete.xml").write_bytes(cte_xml())
    sem_data = montar_previa_sped_xml([tmp_path], EMPRESA, "11/2026", "SP")
    assert any("DT_A_P nao informada" in x for x in sem_data.transportes_d100[0].observacoes)
    com_data = montar_previa_sped_xml(
        [tmp_path], EMPRESA, "11/2026", "SP",
        datas_entrada_confirmadas={CHAVE_CTE: "25/11/2026"},
    )
    assert com_data.transportes_d100[0].d100["DT_A_P"] == "25112026"
    assert not any("DT_A_P nao informada" in x for x in com_data.transportes_d100[0].observacoes)
    assert not any("DT_A_P nao informada" in x for x in com_data.pendencias)


def test_classificacao_lote_conservadora_so_cte_autorizado_e_tomado(tmp_path: Path):
    from src.sped.gerador_xml_cte import sugerir_ctes_credito_a_conferir
    (tmp_path / "frete.xml").write_bytes(cte_xml())
    inv = inventariar_xmls([tmp_path], EMPRESA, "11/2026", uf_estabelecimento="SP")
    propostas = sugerir_ctes_credito_a_conferir(inv.documentos, {})
    assert propostas == {CHAVE_CTE: "CREDITO_A_CONFERIR"}
    assert not sugerir_ctes_credito_a_conferir(
        inv.documentos, {CHAVE_CTE: "SEM_CREDITO"}
    )
    assert not sugerir_ctes_credito_a_conferir(
        inv.documentos, {CHAVE_CTE: "CREDITO_A_CONFERIR"}
    )
    previa = montar_previa_sped_xml(
        [tmp_path], EMPRESA, "11/2026", "SP", creditos_cte_classificados=propostas
    )
    assert previa.transportes_d100[0].tratamento_credito == "CREDITO_A_CONFERIR"
    assert previa.transportes_d100[0].d100["VL_ICMS"] == "REVISAR_CREDITO"
    assert previa.resumo_creditos_cte["credito_apropriado"] is None
    assert previa.apto_gerar_txt is False


def test_d100_municipios_e_tipo_cte_extraidos_do_ide(tmp_path: Path):
    (tmp_path / "frete.xml").write_bytes(
        cte_xml().replace(
            b"<UFIni>SP</UFIni><UFFim>MG</UFFim>",
            b"<tpCTe>0</tpCTe><cMunIni>3550308</cMunIni>"
            b"<xMunIni>Sao Paulo</xMunIni><UFIni>SP</UFIni>"
            b"<cMunFim>3106200</cMunFim><xMunFim>Belo Horizonte</xMunFim>"
            b"<UFFim>MG</UFFim>"
        )
    )
    previa = montar_previa_sped_xml([tmp_path], EMPRESA, "11/2026", "SP")
    d100 = previa.transportes_d100[0].d100
    assert d100["TP_CTE"] == "0"
    assert d100["COD_MUN_ORIG"] == "3550308"
    assert d100["COD_MUN_DEST"] == "3106200"
    assert previa.apto_gerar_txt is False


def test_d100_municipios_ausentes_nao_sao_inventados(tmp_path: Path):
    (tmp_path / "frete.xml").write_bytes(cte_xml())
    previa = montar_previa_sped_xml([tmp_path], EMPRESA, "11/2026", "SP")
    d100 = previa.transportes_d100[0].d100
    assert d100["COD_MUN_ORIG"] == ""
    assert d100["COD_MUN_DEST"] == ""
    assert any(
        "cMunIni/cMunFim" in s
        for s in previa.transportes_d100[0].observacoes
    )


def test_painel_cte_apresenta_evidencias_e_pendencias_sem_apropriar(tmp_path: Path):
    from src.sped.gerador_xml_credito_cte import montar_painel_conferencia_cte
    (tmp_path / "frete.xml").write_bytes(cte_xml())
    (tmp_path / "saida.xml").write_bytes(nfe_saida())
    res = montar_previa_sped_xml(
        [tmp_path], EMPRESA, "11/2026", "SP",
        datas_entrada_confirmadas={CHAVE_CTE: "25/11/2026"},
        creditos_cte_classificados={CHAVE_CTE: "CREDITO_A_CONFERIR"},
        custeio_frete_cte_declarado={CHAVE_CTE: "DESCONTO_REPASSE_DECLARADO"},
    )
    painel = montar_painel_conferencia_cte(
        res.transportes_d100, res.triagem_creditos_cte,
        cnpj=res.cnpj, competencia=res.competencia,
    )
    assert "CT-e 177224433" in painel
    assert CHAVE_CTE in painel and CHAVE_NFE in painel
    assert "DT_A_P: 25112026" in painel
    assert "CST original do CT-e (XML): 00" in painel
    assert "CST para escrituração D190: PENDENTE" in painel
    assert "R$ 26,05" in painel and "R$ 3,13" in painel
    assert "POTENCIAL_CONDICIONADO" in painel
    assert "DESCONTO_REPASSE_DECLARADO" in painel
    assert "extrato" in painel.lower()
    assert "NENHUM CREDITO APROPRIADO" in painel
    assert res.transportes_d100[0].d100["VL_ICMS"] == "REVISAR_CREDITO"
    assert res.resumo_creditos_cte["credito_apropriado"] is None
    assert res.apto_gerar_txt is False


def test_painel_cte_sem_documentos_e_triagem_divergente():
    import pytest
    from src.sped.gerador_xml_credito_cte import montar_painel_conferencia_cte
    vazio = montar_painel_conferencia_cte([], [], cnpj=EMPRESA, competencia="11/2026")
    assert "Nenhum CT-e identificado" in vazio
    assert "ICMS efetivamente apropriado: NAO DEFINIDO" in vazio
    with pytest.raises(ValueError, match="nao corresponde"):
        montar_painel_conferencia_cte(
            [], [{"chave": CHAVE_CTE}],
            cnpj=EMPRESA, competencia="11/2026",
        )


def test_d190_conferencia_xml_cst_candidato_sem_credito_automatico(tmp_path: Path):
    (tmp_path / "frete.xml").write_bytes(cte_xml())
    res = montar_previa_sped_xml([tmp_path], EMPRESA, "11/2026", "SP")
    cte = res.transportes_d100[0]
    analitico = cte.d190[0]
    assert analitico["CST_EFD_CANDIDATO"] == "000"
    assert analitico["CONFERENCIA_CALCULO_XML"] == "CONFERENCIA_MATEMATICA_OK"
    assert analitico["BASE_ICMS_XML_INFORMADA"] is True
    assert analitico["ICMS_XML_INFORMADO"] is True
    assert analitico["BASE_ICMS_XML"] == "26.05"
    assert analitico["REDUCAO_BC_XML"] == ""
    assert analitico["CST_ICMS"] == "REVISAR_ORIGEM"
    assert analitico["VL_ICMS"] == "REVISAR_CREDITO"
    assert cte.icms_destacado_xml == "3.13"
    assert res.resumo["credito_aproveitavel"] is None


def test_d190_alerta_divergencia_matematica_nao_altera_valores(tmp_path: Path):
    xml = cte_xml().replace(b"<vICMS>3.13</vICMS>", b"<vICMS>2.50</vICMS>")
    (tmp_path / "frete.xml").write_bytes(xml)
    res = montar_previa_sped_xml([tmp_path], EMPRESA, "11/2026", "SP")
    analitico = res.transportes_d100[0].d190[0]
    assert analitico["CONFERENCIA_CALCULO_XML"] == "DIVERGENCIA_MATEMATICA_XML"
    assert res.transportes_d100[0].icms_destacado_xml == "2.50"
    assert res.transportes_d100[0].d100["VL_ICMS"] == "REVISAR_CREDITO"
    assert any("divergem matematicamente" in a for a in res.transportes_d100[0].observacoes)


def test_painel_cte_confere_uf_inicio_fim_e_cfop_sem_homologar(tmp_path: Path):
    from src.sped.gerador_xml_credito_cte import montar_painel_conferencia_cte
    (tmp_path / "frete.xml").write_bytes(cte_xml())
    (tmp_path / "saida.xml").write_bytes(nfe_saida())
    res = montar_previa_sped_xml([tmp_path], EMPRESA, "11/2026", "SP")
    painel = montar_painel_conferencia_cte(
        res.transportes_d100, res.triagem_creditos_cte,
        cnpj=res.cnpj, competencia=res.competencia,
        documentos_inventario=res.inventario.documentos,
    )
    assert "UF inicio/fim da prestacao: SP -> MG" in painel
    assert "CFOPs candidatos: 2353: 1" in painel
    assert "Validacao CFOP x trajeto: COMPATIVEL_COM_TRAJETO" in painel
    assert "CST para escrituração D190: PENDENTE" in painel
    assert res.resumo_creditos_cte["credito_apropriado"] is None


def test_painel_cte_sinaliza_trajeto_sem_mudar_cfop_original(tmp_path: Path):
    from src.sped.gerador_xml_credito_cte import montar_painel_conferencia_cte
    (tmp_path / "frete.xml").write_bytes(cte_xml())
    res = montar_previa_sped_xml([tmp_path], EMPRESA, "11/2026", "SP")
    res.transportes_d100[0].d190[0]["CFOP"] = "1353"
    painel = montar_painel_conferencia_cte(
        res.transportes_d100, res.triagem_creditos_cte,
        cnpj=res.cnpj, competencia=res.competencia,
        documentos_inventario=res.inventario.documentos,
    )
    assert "DIVERGENCIA_CFOP_TRAJETO: conferir 2353" in painel
    assert res.transportes_d100[0].d190[0]["CFOP"] == "1353"
    assert res.transportes_d100[0].d190[0]["VL_ICMS"] == "REVISAR_CREDITO"


def test_resumo_trajetos_cte_separa_cfop_e_pendencias_credito(tmp_path: Path):
    from src.sped.gerador_xml_resumo_trajetos_cte import (
        consolidar_trajetos_cte, formatar_resumo_trajetos_cte,
    )
    (tmp_path / "frete.xml").write_bytes(cte_xml())
    (tmp_path / "saida.xml").write_bytes(nfe_saida())
    previa = montar_previa_sped_xml([tmp_path], EMPRESA, "11/2026", "SP")
    r = consolidar_trajetos_cte(
        previa.transportes_d100, previa.inventario.documentos,
    )
    assert r["cfops_compativeis"] == 1
    assert r["cfops_divergentes"] == 0
    assert r["cst_nao_homologado"] == 1
    assert r["base_nao_homologada"] == 1
    assert r["icms_nao_homologado"] == 1
    assert r["por_trajeto"]["SP -> MG"]["frete_documental"] == "26.05"
    assert r["por_trajeto"]["SP -> MG"]["icms_destacado_xml"] == "3.13"
    assert r["credito_apropriado"] is None
    assert r["apto_pva"] is False
    painel = formatar_resumo_trajetos_cte(r)
    assert "CFOP compativel com trajeto: 1 de 1" in painel
    assert "NENHUM CREDITO E110 FOI APROPRIADO" in painel


def test_resumo_cte_sinaliza_cfop_incompativel_sem_alterar_documento(tmp_path: Path):
    from src.sped.gerador_xml_resumo_trajetos_cte import consolidar_trajetos_cte
    (tmp_path / "frete.xml").write_bytes(cte_xml())
    previa = montar_previa_sped_xml([tmp_path], EMPRESA, "11/2026", "SP")
    previa.transportes_d100[0].d190[0]["CFOP"] = "1353"
    r = consolidar_trajetos_cte(
        previa.transportes_d100, previa.inventario.documentos,
    )
    assert r["cfops_divergentes"] == 1
    assert r["cfops_compativeis"] == 0
    assert previa.transportes_d100[0].d190[0]["CFOP"] == "1353"
    assert previa.transportes_d100[0].d190[0]["VL_ICMS"] == "REVISAR_CREDITO"


def test_d100_ind_frt_tomador_remetente_ou_destinatario_comprovado(tmp_path: Path):
    from src.sped.gerador_xml_cte import criar_previa_cte
    from dataclasses import replace
    arquivo = tmp_path / "cte.xml"
    arquivo.write_bytes(cte_xml())
    inv = inventariar_xmls([tmp_path], EMPRESA, "11/2026", uf_estabelecimento="SP")
    documento = inv.documentos[0]
    assert criar_previa_cte(documento).d100["IND_FRT"] == "1"
    # Tomador terceiro (toma4) nao autoriza atribuir 1 automaticamente.
    terceiro = replace(documento, tomador_papel="toma4")
    assert criar_previa_cte(terceiro).d100["IND_FRT"] == ""
    # Emissao de prestacao propria nao equivale a tomador rem/dest.
    prestacao = replace(documento, direcao="SAIDA")
    assert criar_previa_cte(prestacao).d100["IND_FRT"] == ""


def test_d190_xml_sem_base_nao_inventa_base_documentada(tmp_path: Path):
    xml = cte_xml().replace(b"<vBC>26.05</vBC>", b"")
    (tmp_path / "frete.xml").write_bytes(xml)
    res = montar_previa_sped_xml([tmp_path], EMPRESA, "11/2026", "SP")
    analitico = res.transportes_d100[0].d190[0]
    assert analitico["BASE_ICMS_XML_INFORMADA"] is False
    assert analitico["BASE_ICMS_XML"] == "0.00"
    assert analitico["VL_BC_ICMS"] == "REVISAR_CREDITO"
    assert analitico["VL_ICMS"] == "REVISAR_CREDITO"
