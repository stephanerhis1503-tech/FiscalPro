"""Regressao da previa fiscal, sem gerar TXT nem supor credito tributario."""
from pathlib import Path
from zipfile import ZipFile

from src.sped.gerador_xml_previa import montar_previa_sped_xml

CNPJ = "68119724000273"
MATRIZ = "68119724000192"
CHAVE_ENTRADA = "31261068119724000192550020000003291349324050"
CHAVE_SAIDA = "35261168119724000273550020000001271456130194"


def nfe(chave, emit, dest, dh_emi, cfop, valor, icms, *, entrada=False, n_itens=1):
    dets = "".join(
        f"""<det nItem="{i}"><prod><cProd>P{i}</cProd><xProd>CAPACETE</xProd><NCM>65061090</NCM>
        <CFOP>{cfop}</CFOP><uCom>UN</uCom><qCom>1</qCom><vProd>{valor}</vProd></prod>
        <imposto><ICMS><ICMS00><orig>0</orig><CST>00</CST><vBC>{valor}</vBC><pICMS>12</pICMS>
        <vICMS>{icms}</vICMS></ICMS00></ICMS></imposto></det>""" for i in range(1, n_itens + 1)
    )
    return f"""<nfeProc><NFe><infNFe Id="NFe{chave}">
    <ide><mod>55</mod><serie>2</serie><nNF>329</nNF><dhEmi>{dh_emi}</dhEmi><dhSaiEnt>{dh_emi}</dhSaiEnt></ide>
    <emit><CNPJ>{emit}</CNPJ><enderEmit><UF>{'MG' if emit == MATRIZ else 'SP'}</UF></enderEmit></emit>
    <dest><CNPJ>{dest}</CNPJ><enderDest><UF>SP</UF></enderDest></dest>
    {dets}
    <total><ICMSTot><vProd>{str(float(valor) * n_itens)}</vProd><vNF>{str(float(valor) * n_itens)}</vNF>
    <vBC>{str(float(valor) * n_itens)}</vBC><vICMS>{str(float(icms) * n_itens)}</vICMS></ICMSTot></total>
    </infNFe></NFe><protNFe><infProt><cStat>100</cStat></infProt></protNFe></nfeProc>""".encode()


def test_gera_previa_transferencia_com_data_entrada_e_sem_credito_presumido(tmp_path: Path):
    xml = nfe(CHAVE_ENTRADA, MATRIZ, CNPJ, "2026-10-20T14:22:26-03:00", "6152", "37049.16", "0")
    (tmp_path / "entrada.xml").write_bytes(xml)
    res = montar_previa_sped_xml(
        [tmp_path], CNPJ, "11/2026", "SP", {CHAVE_ENTRADA: "09/11/2026"},
    )
    assert len(res.documentos) == 1
    doc = res.documentos[0]
    assert doc.c100["DT_DOC"] == "20102026"
    assert doc.c100["DT_E_S"] == "09112026"
    assert doc.c100["IND_OPER"] == "0"
    assert doc.c170[0]["CFOP"] == "2152"
    assert doc.c190[0]["CFOP"] == "2152"
    assert doc.c100["VL_ICMS"] == "0.00"
    assert res.resumo["credito_aproveitavel"] is None
    assert res.resumo["icms_a_recolher"] is None
    assert not res.apto_gerar_txt
    assert any("transferencia" in p.lower() for p in res.pendencias)


def test_nfe_propria_tem_c190_mas_nao_c170(tmp_path: Path):
    (tmp_path / "saida.xml").write_bytes(
        nfe(CHAVE_SAIDA, CNPJ, "12345678909", "2026-11-25T10:00:00-03:00", "6106", "129.99", "15.60")
    )
    res = montar_previa_sped_xml([tmp_path], CNPJ, "11/2026", "SP")
    assert res.resumo["documentos_saida"] == 1
    assert len(res.documentos[0].c170) == 0
    assert len(res.documentos[0].c190) == 1
    assert res.documentos[0].c190[0]["CFOP"] == "6106"
    assert not res.apto_gerar_txt


def test_previa_exporta_json_mas_nao_txt(tmp_path: Path):
    (tmp_path / "saida.xml").write_bytes(
        nfe(CHAVE_SAIDA, CNPJ, "12345678909", "2026-11-25T10:00:00-03:00", "6106", "129.99", "15.60")
    )
    res = montar_previa_sped_xml([tmp_path], CNPJ, "11/2026", "SP")
    destino = res.salvar_json(tmp_path / "preparacao.json")
    texto = destino.read_text(encoding="utf-8")
    assert '"tipo": "PREVIA_NAO_TRANSMITIR"' in texto
    assert '"apto_gerar_txt": false' in texto


def test_referencia_nfe_ausente_do_lote_e_apontada(tmp_path: Path):
    referencia = "35261168119724000273550020000001261457818710"
    xml = nfe(CHAVE_SAIDA, CNPJ, "12345678909", "2026-11-25T10:00:00-03:00", "6106", "129.99", "15.60")
    xml = xml.replace(b"</ide>", f"<NFref><refNFe>{referencia}</refNFe></NFref></ide>".encode())
    (tmp_path / "saida.xml").write_bytes(xml)
    res = montar_previa_sped_xml([tmp_path], CNPJ, "11/2026", "SP")
    assert res.resumo["quantidade_referencias_fora_lote"] == 1
    assert res.resumo["nfe_referenciadas_fora_lote"] == [referencia]
    assert res.documentos[0].referencias_nfe == [referencia]
    assert any(referencia in p and "fora do lote" in p for p in res.pendencias)


def test_cod_pais_0150_prestador_brasileiro_apenas_com_ibge_e_uf_coerentes():
    from src.sped.gerador_xml_previa import _completar_cod_pais_brasil_0150
    prestador = {
        "COD_PART": "03007331007405", "CNPJ": "03007331007405",
        "CPF": "", "COD_MUN": "3509205", "UF_CONFERENCIA": "SP", "COD_PAIS": "",
    }
    assert _completar_cod_pais_brasil_0150(prestador) is True
    assert prestador["COD_PAIS"] == "1058"
    assert _completar_cod_pais_brasil_0150(prestador) is False


def test_cod_pais_0150_nao_infere_se_uf_municipio_conflitam():
    from src.sped.gerador_xml_previa import _completar_cod_pais_brasil_0150
    prestador = {
        "COD_PART": "03007331007405", "CNPJ": "03007331007405",
        "CPF": "", "COD_MUN": "3509205", "UF_CONFERENCIA": "MG", "COD_PAIS": "",
    }
    assert _completar_cod_pais_brasil_0150(prestador) is False
    assert prestador["COD_PAIS"] == ""


def test_cod_pais_0150_nao_substitui_valor_informado():
    from src.sped.gerador_xml_previa import _completar_cod_pais_brasil_0150
    prestador = {
        "COD_PART": "03007331007405", "CNPJ": "03007331007405",
        "CPF": "", "COD_MUN": "3509205", "UF_CONFERENCIA": "SP", "COD_PAIS": "1058",
    }
    assert _completar_cod_pais_brasil_0150(prestador) is False
    assert prestador["COD_PAIS"] == "1058"


def test_retorno_simbolico_emitido_pela_filial_e_entrada_sem_credito(tmp_path: Path):
    """NF-e 158 de entrada propria (tpNF=0), nao confundir com venda 159."""
    from src.sped.gerador_xml_inventario import inventariar_xmls
    chave = "35261168119724000273550020000001581981783797"
    xml = nfe(
        chave, CNPJ, "03007331019837", "2026-11-29T15:25:32-03:00",
        "2907", "65.69", "0",
    )
    xml = xml.replace(b"<ide>", b"<ide><tpNF>0</tpNF>")
    xml = xml.replace(
        b"<ICMS00><orig>0</orig><CST>00</CST>",
        b"<ICMS40><orig>0</orig><CST>41</CST>",
    ).replace(b"</ICMS00>", b"</ICMS40>")
    (tmp_path / "nf158.xml").write_bytes(xml)
    inv = inventariar_xmls([tmp_path], CNPJ, "11/2026", uf_estabelecimento="SP")
    assert len(inv.documentos) == 1
    assert inv.documentos[0].direcao == "ENTRADA"
    assert inv.documentos[0].tipo_nf == "0"
    resultado = montar_previa_sped_xml(
        [tmp_path], CNPJ, "11/2026", "SP",
        {chave: "29/11/2026"},
    )
    assert resultado.resumo["documentos_saida"] == 0
    assert resultado.resumo["documentos_entrada"] == 1
    reg = resultado.documentos[0]
    assert reg.c100["IND_OPER"] == "0"
    assert reg.c100["IND_EMIT"] == "0"
    assert reg.c100["COD_PART"] == "03007331019837"
    assert reg.c170[0]["IND_MOV"] == "1"
    assert reg.c170[0]["CFOP"] == "2907"
    assert reg.c190[0]["CFOP"] == "2907"
    assert reg.c100["VL_ICMS"] == "0.00"
    assert resultado.resumo["credito_aproveitavel"] is None
    assert any("RETORNO_SIMBOLICO_2907" in a for a in reg.alertas)
    assert resultado.apto_gerar_txt is False


def test_emissao_propria_saida_tp_nf_1_preservada(tmp_path: Path):
    xml = nfe(CHAVE_SAIDA, CNPJ, "12345678909", "2026-11-25T10:00:00-03:00", "6106", "129.99", "15.60")
    xml = xml.replace(b"<ide>", b"<ide><tpNF>1</tpNF>")
    (tmp_path / "saida.xml").write_bytes(xml)
    resultado = montar_previa_sped_xml([tmp_path], CNPJ, "11/2026", "SP")
    assert resultado.documentos[0].c100["IND_OPER"] == "1"
    assert resultado.documentos[0].c100["IND_EMIT"] == "0"
    assert resultado.resumo["documentos_saida"] == 1
    assert not resultado.documentos[0].c170


def test_transferencia_autorizada_sem_dia_entrada_nao_altera_cod_sit(tmp_path: Path):
    """Protocolo 100 comprova autorizacao, mas nao a data de recebimento."""
    xml = nfe(
        CHAVE_ENTRADA, MATRIZ, CNPJ, "2026-10-20T14:22:26-03:00",
        "6152", "37049.16", "0",
    )
    (tmp_path / "entrada.xml").write_bytes(xml)
    previa = montar_previa_sped_xml([tmp_path], CNPJ, "11/2026", "SP")
    assert previa.documentos[0].c100["COD_SIT"] == "00"
    assert previa.documentos[0].c100["DT_E_S"] == ""
    assert any("Data efetiva de entrada sem confirmacao" in a
               for a in previa.documentos[0].alertas)
    assert previa.apto_gerar_txt is False


def test_transferencia_sem_protocolo_nao_presume_cod_sit_regular(tmp_path: Path):
    xml = nfe(
        CHAVE_ENTRADA, MATRIZ, CNPJ, "2026-10-20T14:22:26-03:00",
        "6152", "37049.16", "0",
    ).replace(b"<cStat>100</cStat>", b"")
    (tmp_path / "entrada.xml").write_bytes(xml)
    previa = montar_previa_sped_xml([tmp_path], CNPJ, "11/2026", "SP")
    assert previa.documentos[0].c100["COD_SIT"] == "REVISAR"
    assert previa.apto_gerar_txt is False


def test_transferencia_autorizada_com_data_confirmada_preserva_cod_sit(tmp_path: Path):
    (tmp_path / "entrada.xml").write_bytes(nfe(
        CHAVE_ENTRADA, MATRIZ, CNPJ, "2026-10-20T14:22:26-03:00",
        "6152", "37049.16", "0",
    ))
    previa = montar_previa_sped_xml(
        [tmp_path], CNPJ, "11/2026", "SP",
        {CHAVE_ENTRADA: "09/11/2026"},
    )
    assert previa.documentos[0].c100["COD_SIT"] == "00"
    assert previa.documentos[0].c100["DT_E_S"] == "09112026"


def test_participante_nfe_preserva_endereco_do_xml_sem_inventar_outros_campos():
    import xml.etree.ElementTree as ET
    from src.sped.gerador_xml_previa import _participante
    no = ET.fromstring(
        "<dest><CPF>12345678901</CPF><xNome>CLIENTE TESTE</xNome>"
        "<enderDest><xLgr>RUA DE TESTE</xLgr><nro>25</nro>"
        "<xCpl>APTO 1</xCpl><xBairro>CENTRO</xBairro>"
        "<cMun>3550308</cMun><UF>SP</UF></enderDest></dest>"
    )
    parte = _participante(no)
    assert parte["END"] == "RUA DE TESTE"
    assert parte["NUM"] == "25"
    assert parte["COMPL"] == "APTO 1"
    assert parte["BAIRRO"] == "CENTRO"
    sem_endereco = _participante(ET.fromstring("<dest><CPF>12345678901</CPF></dest>"))
    assert sem_endereco["END"] == ""
    assert sem_endereco["NUM"] == ""


def test_indicadores_c100_extraidos_somente_quando_nfe_declara():
    import xml.etree.ElementTree as ET
    from src.sped.gerador_xml_previa import _indicadores_c100_xml
    def verificar(xml: str):
        return _indicadores_c100_xml(ET.fromstring(xml))
    assert verificar("<infNFe><transp><modFrete>9</modFrete></transp>"
                     "<pag><detPag><indPag>0</indPag><tPag>01</tPag></detPag></pag></infNFe>") == {
                         "IND_FRT": "9", "IND_PGTO": "0"}
    assert verificar("<infNFe><transp><modFrete>0</modFrete></transp>"
                     "<pag><detPag><tPag>90</tPag></detPag></pag></infNFe>") == {
                         "IND_FRT": "0", "IND_PGTO": "9"}
    assert verificar("<infNFe><pag><detPag><tPag>03</tPag></detPag></pag></infNFe>") == {
        "IND_FRT": "", "IND_PGTO": ""}
    assert verificar("<infNFe><transp><modFrete>9</modFrete></transp>"
                     "<pag><detPag><indPag>0</indPag><tPag>03</tPag></detPag>"
                     "<detPag><indPag>1</indPag><tPag>15</tPag></detPag></pag></infNFe>") == {
                         "IND_FRT": "9", "IND_PGTO": ""}
