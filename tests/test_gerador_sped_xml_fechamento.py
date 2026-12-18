"""Regras de bloqueio do pre-fechamento da EFD a partir de XMLs."""
from pathlib import Path
from src.sped.gerador_xml_previa import montar_previa_sped_xml
from src.sped.gerador_xml_fechamento import diagnosticar_pre_fechamento
from src.sped.gerador_xml_apuracao import ConfirmacoesICMSXML, conferir_apuracao_icms

EMPRESA = "68119724000273"
CHAVE = "31261068119724000192550020000003291349324050"

def transferencia():
    return f"""<nfeProc><NFe><infNFe Id="NFe{CHAVE}">
      <ide><mod>55</mod><serie>2</serie><nNF>329</nNF>
      <dhEmi>2026-10-20T14:22:26-03:00</dhEmi></ide>
      <emit><CNPJ>68119724000192</CNPJ><xNome>MATRIZ</xNome>
      <enderEmit><UF>MG</UF><cMun>3106200</cMun></enderEmit></emit>
      <dest><CNPJ>{EMPRESA}</CNPJ><enderDest><UF>SP</UF></enderDest></dest>
      <det nItem="1"><prod><cProd>ABC</cProd><xProd>PECA</xProd>
      <NCM>87141000</NCM><CFOP>6152</CFOP><uCom>UN</uCom>
      <qCom>1</qCom><vProd>37049.16</vProd></prod>
      <imposto><ICMS><ICMS40><orig>0</orig><CST>41</CST></ICMS40></ICMS></imposto></det>
      <total><ICMSTot><vNF>37049.16</vNF><vProd>37049.16</vProd><vICMS>0</vICMS>
      </ICMSTot></total></infNFe></NFe>
      <protNFe><infProt><cStat>100</cStat></infProt></protNFe></nfeProc>""".encode()

def test_diagnostico_exige_cadastro_apuracao_e_revisao(tmp_path: Path):
    (tmp_path / "transferencia.xml").write_bytes(transferencia())
    previa = montar_previa_sped_xml([tmp_path], EMPRESA, "11/2026", "SP",
                                     {CHAVE: "09/11/2026"})
    resultado = diagnosticar_pre_fechamento(previa)
    codigos = {p.codigo for p in resultado.pendencias}
    assert "CAD_IE" in codigos
    assert "CAD_CODIGO_MUNICIPIO" in codigos
    assert "CAD_CRC_CONTADOR" in codigos
    assert "ICMS_SEM_APURACAO" in codigos
    assert "DEMAIS_REGISTROS" in codigos
    assert "PVA_PENDENTE" in codigos
    assert "ENTRADA_SEM_DATA" not in codigos
    assert not resultado.pronto_para_txt
    assert resultado.documentos_nfe == 1
    assert resultado.documentos_cte == 0

def test_confirmacoes_zero_nao_produzem_apuracao_completa(tmp_path: Path):
    (tmp_path / "transferencia.xml").write_bytes(transferencia())
    previa = montar_previa_sped_xml([tmp_path], EMPRESA, "11/2026", "SP",
                                     {CHAVE: "09/11/2026"})
    c = ConfirmacoesICMSXML(EMPRESA, "11/2026")
    c.informar_saldo_credor_anterior("0.00")
    c.informar_credito_transferencia(CHAVE, "0.00")
    campos = c.campos_e110_declarados()
    memoria = conferir_apuracao_icms(campos, set(campos))
    resultado = diagnosticar_pre_fechamento(previa, apuracao_icms=memoria)
    assert memoria.situacao == "INCOMPLETA"
    assert "ICMS_SEM_APURACAO" in {p.codigo for p in resultado.pendencias}
    assert not resultado.pronto_para_txt

def test_cadastro_informado_nao_ignora_regras_do_pva(tmp_path: Path):
    (tmp_path / "transferencia.xml").write_bytes(transferencia())
    previa = montar_previa_sped_xml([tmp_path], EMPRESA, "11/2026", "SP",
                                     {CHAVE: "09/11/2026"})
    cadastro = {
      "razao_social": "ROTA SPORTIVA LTDA", "ie": "123456789", 
      "codigo_municipio": "3550308", "perfil_efd": "A", "ind_ativ": "1",
      "nome_contador": "CONTADOR TESTE", "cpf_contador": "12345678909",
      "crc_contador": "SP000000O",
    }
    resultado = diagnosticar_pre_fechamento(
      previa, cadastro,
      conciliacao_documental_confirmada=True,
      catalogo_produtos_conferido=True,
      aplicabilidade_blocos_conferida=True,
    )
    codigos = {p.codigo for p in resultado.pendencias}
    assert not any(p.codigo.startswith("CAD_") for p in resultado.pendencias)
    assert "PVA_PENDENTE" in codigos
    assert resultado.blocos_conferidos["0"] == "CADASTRO_INFORMADO_NAO_VALIDADO"
    assert not resultado.pronto_para_txt

def test_codigo_municipio_invalido_bloqueia(tmp_path: Path):
    (tmp_path / "transferencia.xml").write_bytes(transferencia())
    previa = montar_previa_sped_xml([tmp_path], EMPRESA, "11/2026", "SP",
                                     {CHAVE: "09/11/2026"})
    resultado = diagnosticar_pre_fechamento(previa, {"codigo_municipio": "123"})
    assert "CAD_MUNICIPIO_INVALIDO" in {p.codigo for p in resultado.pendencias}
