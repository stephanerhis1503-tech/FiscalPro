"""Evento fiscal de cancelamento de NF-e, sem presumir cancelamento comercial.

Regra: procEventoNFe 110111, cStat 135, chave/CNPJ/competencia/ambiente
coerentes. C100 02 sem filhos; sem impacto indevido no credito do CT-e.
"""
from pathlib import Path
from zipfile import ZipFile

from src.sped.gerador_xml_inventario import inventariar_xmls
from src.sped.gerador_xml_previa import montar_previa_sped_xml
from src.sped.gerador_xml_pre_apuracao_e110 import montar_pre_apuracao_e110
from src.sped.gerador_xml_apuracao_automatica import preparar_apuracao_automatica
from src.sped.gerador_xml_txt_rascunho import montar_rascunho_txt

CNPJ = "68119724000273"
CHAVE = "35261268119724000273550020000004211220744705"
PROTOCOLO = "135265421287266"


def nota_icms():
    return f"""<nfeProc><NFe><infNFe Id="NFe{CHAVE}">
      <ide><mod>55</mod><serie>2</serie><nNF>421</nNF>
      <dhEmi>2026-12-09T08:02:29-03:00</dhEmi><tpNF>1</tpNF></ide>
      <emit><CNPJ>{CNPJ}</CNPJ><enderEmit><UF>SP</UF></enderEmit></emit>
      <dest><CPF>29264745807</CPF><xNome>CONSUMIDOR</xNome></dest>
      <det nItem="1"><prod><cProd>CAP-488BC</cProd><xProd>CAPACETE</xProd>
      <NCM>65061000</NCM><CFOP>5106</CFOP><uCom>UN</uCom>
      <qCom>1.0000</qCom><vProd>129.99</vProd></prod>
      <imposto><ICMS><ICMS00><orig>0</orig><CST>00</CST><vBC>129.99</vBC>
      <pICMS>18.00</pICMS><vICMS>23.40</vICMS></ICMS00></ICMS></imposto></det>
      <total><ICMSTot><vProd>129.99</vProd><vNF>129.99</vNF>
      <vBC>129.99</vBC><vICMS>23.40</vICMS></ICMSTot></total>
      </infNFe></NFe>
      <protNFe><infProt><cStat>100</cStat></infProt></protNFe>
    </nfeProc>""".encode()


def evento(status="135", chave=CHAVE, cnpj=CNPJ, tipo="110111", ambiente="1"):
    return f"""<procEventoNFe xmlns="http://www.portalfiscal.inf.br/nfe">
     <evento><infEvento Id="ID{tipo}{chave}01">
       <tpAmb>{ambiente}</tpAmb><CNPJ>{cnpj}</CNPJ><chNFe>{chave}</chNFe>
       <dhEvento>2026-12-09T08:05:34-03:00</dhEvento>
       <tpEvento>{tipo}</tpEvento><nSeqEvento>1</nSeqEvento>
       <detEvento><descEvento>Cancelamento</descEvento></detEvento>
     </infEvento></evento>
     <retEvento><infEvento><tpAmb>{ambiente}</tpAmb><cStat>{status}</cStat>
       <tpEvento>{tipo}</tpEvento><nSeqEvento>1</nSeqEvento>
       <chNFe>{chave}</chNFe><dhRegEvento>2026-12-09T08:05:36-03:00</dhRegEvento>
       <nProt>{PROTOCOLO}</nProt></infEvento></retEvento>
    </procEventoNFe>""".encode()


def test_arquivo_evento_cancelamento_em_ordem_inversa(tmp_path: Path):
    (tmp_path / "a_evento.xml").write_bytes(evento())
    (tmp_path / "z_nota.xml").write_bytes(nota_icms())
    resumo = inventariar_xmls([tmp_path], CNPJ, "12/2026", "SP")
    assert len(resumo.documentos) == 1
    assert resumo.documentos[0].situacao == "CANCELADA_SEFAZ"
    assert len(resumo.eventos_cancelamento) == 1
    assert resumo.eventos_cancelamento[0]["numero_protocolo"] == PROTOCOLO
    assert not any("sem XML original" in x for x in resumo.pendencias)


def test_cancelamento_gera_c100_sem_c190_e_tira_icms_de_apuracao(tmp_path: Path):
    (tmp_path / "nota.xml").write_bytes(nota_icms())
    (tmp_path / "evento.xml").write_bytes(evento())
    previa = montar_previa_sped_xml([tmp_path], CNPJ, "12/2026", "SP")
    doc = previa.documentos[0]
    assert doc.c100["COD_SIT"] == "02"
    assert doc.c100["IND_OPER"] == "1"
    assert doc.c190 == []
    assert doc.c170 == []
    assert doc.c101_candidato is None
    assert previa.resumo["documentos_saida_cancelados"] == 1
    assert previa.resumo["icms_destacado_saidas_xml"] == "0.00"
    assert previa.resumo["valor_saidas_xml"] == "0.00"
    assert len(previa.salvar_json(tmp_path / "previa.json").read_text()) > 0
    memoria = montar_pre_apuracao_e110(previa)
    assert memoria.quantidade_nfes_saida_encontradas == 0
    # Nao há venda valida no lote sintético: proposta E110 permanece bloqueada.
    assert memoria.icms_proprio_debito_candidato_lote is None
    painel = preparar_apuracao_automatica(previa)
    assert painel["debito_documental_c100_c190"] is None
    previa.cadastro_preliminar = {}
    txt = montar_rascunho_txt(previa)
    assert "|C100|1|0|" in txt
    assert "|02|" in txt
    assert "|C190|" not in txt
    assert "|C170|" not in txt


def test_evento_rejeitado_nao_cancela_nota(tmp_path: Path):
    (tmp_path / "nota.xml").write_bytes(nota_icms())
    (tmp_path / "evento.xml").write_bytes(evento(status="573"))
    r = inventariar_xmls([tmp_path], CNPJ, "12/2026", "SP")
    assert r.documentos[0].situacao == "AUTORIZADA"
    assert not r.eventos_cancelamento
    assert any("status SEFAZ" in s for s in r.pendencias)


def test_evento_outro_cnpj_nao_cancela(tmp_path: Path):
    (tmp_path / "nota.xml").write_bytes(nota_icms())
    (tmp_path / "evento.xml").write_bytes(evento(cnpj="68119724000192"))
    r = inventariar_xmls([tmp_path], CNPJ, "12/2026", "SP")
    assert r.documentos[0].situacao == "AUTORIZADA"
    assert not r.eventos_cancelamento
    assert any("chave/CNPJ" in s for s in r.pendencias)


def test_evento_em_zip_e_na_mesma_competencia(tmp_path: Path):
    (tmp_path / "nota.xml").write_bytes(nota_icms())
    with ZipFile(tmp_path / "eventos.zip", "w") as pacote:
        pacote.writestr("procEventoNFe.xml", evento())
    r = inventariar_xmls([tmp_path], CNPJ, "12/2026", "SP")
    assert len(r.eventos_cancelamento) == 1
    assert r.documentos[0].situacao == "CANCELADA_SEFAZ"


def test_evento_sem_nota_original_nao_gera_nfe_fantasma(tmp_path: Path):
    (tmp_path / "evento.xml").write_bytes(evento())
    r = inventariar_xmls([tmp_path], CNPJ, "12/2026", "SP")
    assert not r.documentos
    assert any("sem XML original" in x for x in r.pendencias)


CHAVE_420 = "35261268119724000273550020000004201722155997"


def test_duas_nfe_canceladas_entrada_propria_e_saida(tmp_path: Path):
    # A NF-e 420 e uma entrada de emissao propria (CFOP 1949);
    # a 421 e uma saida. Ambas tiveram cStat 135 na mesma competencia.
    entrada = nota_icms().replace(CHAVE.encode(), CHAVE_420.encode())
    entrada = entrada.replace(b"<nNF>421</nNF>", b"<nNF>420</nNF>")
    entrada = entrada.replace(b"<tpNF>1</tpNF>", b"<tpNF>0</tpNF>")
    entrada = entrada.replace(b"<CFOP>5106</CFOP>", b"<CFOP>1949</CFOP>")
    (tmp_path / "420_nfe.xml").write_bytes(entrada)
    (tmp_path / "420_evento.xml").write_bytes(
        evento(chave=CHAVE_420).replace(
            b"135265421287266", b"135265421288515"
        )
    )
    (tmp_path / "421_nfe.xml").write_bytes(nota_icms())
    (tmp_path / "421_evento.xml").write_bytes(evento())
    inventario = inventariar_xmls([tmp_path], CNPJ, "12/2026", "SP")
    assert len(inventario.eventos_cancelamento) == 2
    assert {d.situacao for d in inventario.documentos} == {"CANCELADA_SEFAZ"}
    previa = montar_previa_sped_xml([tmp_path], CNPJ, "12/2026", "SP")
    assert len(previa.documentos) == 2
    por_chave = {d.chave: d for d in previa.documentos}
    assert por_chave[CHAVE_420].c100["COD_SIT"] == "02"
    assert por_chave[CHAVE_420].c100["IND_OPER"] == "0"
    assert por_chave[CHAVE].c100["COD_SIT"] == "02"
    assert por_chave[CHAVE].c100["IND_OPER"] == "1"
    assert all(not d.c170 and not d.c190 for d in previa.documentos)
    assert previa.resumo["documentos_saida_cancelados"] == 1
    assert previa.resumo["eventos_cancelamento_135"] == 2
    assert previa.resumo["icms_destacado_saidas_xml"] == "0.00"
    from src.sped.gerador_xml_auditoria_entradas import auditar_icms_entradas
    auditoria = auditar_icms_entradas(previa)
    assert auditoria["contagem"]["nfe_entrada"] == 0
    painel = preparar_apuracao_automatica(previa)
    assert painel["nfe_entradas_observadas"] == 0
    assert painel["debito_documental_c100_c190"] is None


def test_credito_potencial_cte_cancelada_revisar_sem_apropriar():
    from types import SimpleNamespace
    from src.sped.gerador_xml_cte import PreviaCTe
    from src.sped.gerador_xml_credito_cte import analisar_credito_cte
    from src.sped.gerador_xml_inventario import DocumentoXML

    cte = PreviaCTe(
        chave="3" * 44,
        d100={"COD_SIT": "00", "DT_A_P": "09122026"},
        nfe_referenciadas=[CHAVE],
        icms_destacado_xml="3.13",
        tratamento_credito="CREDITO_A_CONFERIR",
    )
    doc_cte = DocumentoXML(
        chave=cte.chave, modelo="57", numero="159859485", serie="1",
        emissao="2026-12-09", emitente="03007331007901",
        destinatario=CNPJ, valor="26.05", direcao="ENTRADA",
        situacao="AUTORIZADA", origem="cte.xml", tomador_cnpj=CNPJ,
        uf_inicio_prestacao="PR", uf_fim_prestacao="SC",
    )
    nota = SimpleNamespace(
        chave=CHAVE,
        c100={"IND_OPER": "1", "COD_SIT": "02"},
        c190=[],
    )
    revisao = analisar_credito_cte(cte, doc_cte, [nota], CNPJ)
    assert revisao.situacao == "REVISAR_NFE_CANCELADA"
    assert revisao.credito_potencial is None
    assert revisao.credito_apropriado is None
    assert revisao.icms_destacado_xml == "3.13"
    assert any(CHAVE in aviso for aviso in revisao.impedimentos_ou_alertas)
