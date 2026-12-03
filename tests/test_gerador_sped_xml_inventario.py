"""Testes da triagem inicial de XMLs para geracao de EFD."""
from pathlib import Path
from zipfile import ZipFile
from src.sped.gerador_xml_inventario import inventariar_xmls

EMPRESA = "12345678000195"
CHAVE = "31261012345678000195550010000000011000000010"


def xml_nfe(chave=CHAVE, destino=EMPRESA, status="100"):
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<nfeProc xmlns="http://www.portalfiscal.inf.br/nfe">
  <NFe><infNFe Id="NFe{chave}">
    <ide><mod>55</mod><serie>1</serie><nNF>1</nNF><dhEmi>2026-10-10T12:00:00-03:00</dhEmi><finNFe>1</finNFe></ide>
    <emit><CNPJ>99999999000199</CNPJ></emit>
    <dest><CNPJ>{destino}</CNPJ></dest>
    <det nItem="1"><prod><cProd>ABC</cProd></prod></det>
    <total><ICMSTot><vNF>120.00</vNF></ICMSTot></total>
  </infNFe></NFe>
  <protNFe><infProt><cStat>{status}</cStat></infProt></protNFe>
</nfeProc>""".encode()


def test_importa_xml_e_elimina_duplicados(tmp_path: Path):
    (tmp_path / "entrada.xml").write_bytes(xml_nfe())
    with ZipFile(tmp_path / "repetidos.zip", "w") as z:
        z.writestr("mesma.xml", xml_nfe())
    resultado = inventariar_xmls([tmp_path], EMPRESA, "10/2026")
    assert len(resultado.documentos) == 1
    assert resultado.documentos[0].direcao == "ENTRADA"
    assert resultado.documentos[0].itens == 1
    assert len(resultado.duplicados) == 1
    assert not resultado.apto_gerar_sped


def test_sinaliza_documento_que_nao_pertence_a_empresa(tmp_path: Path):
    (tmp_path / "outra.xml").write_bytes(xml_nfe(destino="11111111000111"))
    resultado = inventariar_xmls([tmp_path], EMPRESA, "10/2026")
    assert not resultado.documentos
    assert any("nao consta" in p for p in resultado.pendencias)


def test_nao_confunde_triagem_com_sped_valido(tmp_path: Path):
    (tmp_path / "sem_protocolo.xml").write_bytes(xml_nfe(status=""))
    resultado = inventariar_xmls([tmp_path], EMPRESA, "10/2026")
    assert len(resultado.documentos) == 1
    assert resultado.documentos[0].situacao == "REVISAR_SEM_PROTOCOLO"
    assert not resultado.apto_gerar_sped
    saida = resultado.salvar_json(tmp_path / "inventario.json")
    assert saida.exists()
    assert '"apto_gerar_sped": false' in saida.read_text(encoding="utf-8")


def test_nao_importa_mes_incorreto(tmp_path: Path):
    (tmp_path / "nota.xml").write_bytes(xml_nfe())
    resultado = inventariar_xmls([tmp_path], EMPRESA, "11/2026")
    assert not resultado.documentos
    assert any("outra competencia" in p for p in resultado.pendencias)


def test_entrada_mes_anterior_fica_pendente_e_nao_e_descartada(tmp_path: Path):
    anterior = xml_nfe().replace(b"2026-10-10", b"2026-10-20")
    (tmp_path / "entrada_anterior.xml").write_bytes(anterior)
    resultado = inventariar_xmls([tmp_path], EMPRESA, "11/2026")
    assert len(resultado.documentos) == 1
    assert resultado.documentos[0].direcao == "ENTRADA"
    assert resultado.documentos[0].situacao == "REVISAR_DATA_ENTRADA"
    assert any("REVISAR_DATA_ENTRADA" in p for p in resultado.pendencias)
