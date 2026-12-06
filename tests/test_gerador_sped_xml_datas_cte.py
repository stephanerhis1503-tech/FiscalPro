"""Datas de emissao do CT-e sao apenas sugestoes para DT_A_P."""
from pathlib import Path
from src.sped.gerador_xml_inventario import inventariar_xmls
from src.sped.gerador_xml_datas_cte import sugerir_datas_cte_emissao

EMPRESA = "68119724000273"
CHAVE = "35261103007331007405570011772244331890431970"

def cte():
    return f"""<cteProc><CTe><infCte Id="CTe{CHAVE}">
    <ide><mod>57</mod><serie>1</serie><nCT>177224433</nCT>
    <dhEmi>2026-11-25T10:30:00-03:00</dhEmi>
    <UFIni>SP</UFIni><UFFim>MG</UFFim><toma3><toma>0</toma></toma3></ide>
    <emit><CNPJ>03007331007405</CNPJ><enderEmit><UF>SP</UF></enderEmit></emit>
    <rem><CNPJ>{EMPRESA}</CNPJ><enderReme><UF>SP</UF></enderReme></rem>
    <dest><CPF>09043269697</CPF><enderDest><UF>MG</UF></enderDest></dest>
    <vPrest><vTPrest>26.05</vTPrest></vPrest>
    </infCte></CTe><protCTe><infProt><cStat>100</cStat></infProt></protCTe></cteProc>""".encode()

def test_sugere_dhEmi_sem_confirmar_automaticamente(tmp_path: Path):
    (tmp_path / "cte.xml").write_bytes(cte())
    inv = inventariar_xmls([tmp_path], EMPRESA, "11/2026", uf_estabelecimento="SP")
    assert len(inv.documentos) == 1
    assert inv.documentos[0].data_entrada_efetiva == ""
    sugestao = sugerir_datas_cte_emissao(inv.documentos, "11/2026")
    assert sugestao == {CHAVE: "25/11/2026"}
    assert inv.documentos[0].data_entrada_efetiva == ""

def test_nao_sugere_novamente_data_ja_confirmada(tmp_path: Path):
    (tmp_path / "cte.xml").write_bytes(cte())
    inv = inventariar_xmls([tmp_path], EMPRESA, "11/2026", uf_estabelecimento="SP")
    assert not sugerir_datas_cte_emissao(inv.documentos, "11/2026", {CHAVE:"26/11/2026"})

def test_sugestao_em_lote_pode_ser_confirmada_sem_alterar_XML(tmp_path: Path):
    origem = tmp_path / "cte.xml"
    origem.write_bytes(cte())
    anterior = origem.read_bytes()
    inv = inventariar_xmls([tmp_path], EMPRESA, "11/2026", uf_estabelecimento="SP")
    sugestoes = sugerir_datas_cte_emissao(inv.documentos, "11/2026")
    confirmado = inventariar_xmls([tmp_path], EMPRESA, "11/2026",
                                  uf_estabelecimento="SP",
                                  datas_entrada_confirmadas=sugestoes)
    assert confirmado.documentos[0].data_entrada_efetiva == "2026-11-25"
    assert origem.read_bytes() == anterior
    assert not confirmado.apto_gerar_sped

def test_ignora_cte_sem_protocolo(tmp_path: Path):
    (tmp_path / "cte.xml").write_bytes(cte().replace(b"<cStat>100</cStat>", b""))
    inv = inventariar_xmls([tmp_path], EMPRESA, "11/2026", uf_estabelecimento="SP")
    assert not sugerir_datas_cte_emissao(inv.documentos, "11/2026")
