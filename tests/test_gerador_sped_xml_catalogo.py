"""Validacao de confirmacoes TIPO_ITEM 00 por NF-e, sem TXTs."""
from pathlib import Path
import json
import pytest
from src.sped.gerador_xml_previa import montar_previa_sped_xml
from src.sped.gerador_xml_catalogo import aplicar_tipos_item_confirmados, codigos_revenda_transferencia

CNPJ="68119724000273"
CHAVE="31261068119724000192550020000003291349324050"
MATRIZ="68119724000192"

def xml():
    itens = "".join(
        f'<det nItem="{i}"><prod><cProd>CAP-{i:03d}</cProd><cEAN>789900000{i:04d}</cEAN><xProd>CAPACETE</xProd><CFOP>6152</CFOP><NCM>65061090</NCM><CEST>0101300</CEST><uCom>UNID</uCom><qCom>1</qCom><vProd>100</vProd></prod><imposto><ICMS><ICMS40><orig>0</orig><CST>41</CST></ICMS40></ICMS></imposto></det>'
        for i in range(1,19))
    return f'<nfeProc><NFe><infNFe Id="NFe{CHAVE}"><ide><mod>55</mod><serie>2</serie><nNF>329</nNF><dhEmi>2026-10-20T14:22:26-03:00</dhEmi></ide><emit><CNPJ>{MATRIZ}</CNPJ><enderEmit><UF>MG</UF></enderEmit></emit><dest><CNPJ>{CNPJ}</CNPJ><enderDest><UF>SP</UF></enderDest></dest>{itens}<total><ICMSTot><vNF>1800</vNF><vProd>1800</vProd><vICMS>0</vICMS></ICMSTot></total></infNFe></NFe><protNFe><infProt><cStat>100</cStat></infProt></protNFe></nfeProc>'.encode()

def montar(tmp_path:Path):
    (tmp_path/"transferencia.xml").write_bytes(xml())
    return montar_previa_sped_xml([tmp_path],CNPJ,"11/2026","SP",{CHAVE:"09/11/2026"})

def test_18_codigos_mercadorias_revenda_mas_0190_ainda_pendente(tmp_path):
    p=montar(tmp_path)
    codigos=codigos_revenda_transferencia(p,CHAVE)
    assert len(codigos)==18
    d=aplicar_tipos_item_confirmados(p,{CHAVE:dict.fromkeys(codigos,"00")})
    assert all(x["TIPO_ITEM"]=="00" for x in p.produtos_0200)
    assert d["qtd_itens_tipo_00_confirmados"]==18
    assert d["qtd_tipos_pendentes"]==0
    assert d["unidades_0190_descricao_pendente"]==["UNID"]
    assert d["catalogo_homologado"] is False
    assert p.documentos[0].c170[0]["CFOP"]=="2152"
    assert not p.apto_gerar_txt

def test_codigo_de_outro_documento_nao_altera_parcialmente(tmp_path):
    p=montar(tmp_path)
    with pytest.raises(ValueError):
        aplicar_tipos_item_confirmados(p,{CHAVE:{"CAP-001":"00","INVALIDO":"00"}})
    assert all(x["TIPO_ITEM"]=="REVISAR" for x in p.produtos_0200)

def test_chave_nfe_nao_presente_rejeitada(tmp_path):
    p=montar(tmp_path)
    with pytest.raises(ValueError):
        aplicar_tipos_item_confirmados(p,{"3"*44:{"CAP-001":"00"}})

def test_tipo_item_nao_confirmado_rejeitado(tmp_path):
    p=montar(tmp_path)
    with pytest.raises(ValueError):
        aplicar_tipos_item_confirmados(p,{CHAVE:{"CAP-001":"01"}})

def test_sem_declaracao_nao_assume_00(tmp_path):
    p=montar(tmp_path)
    d=aplicar_tipos_item_confirmados(p,{})
    assert d["qtd_tipos_pendentes"]==18
    assert all(x["TIPO_ITEM"]=="REVISAR" for x in p.produtos_0200)

def test_exporta_declaracao_mantendo_xml_original(tmp_path):
    p=montar(tmp_path)
    origem=(tmp_path/"transferencia.xml").read_bytes()
    codigos=codigos_revenda_transferencia(p,CHAVE)
    p.diagnostico_catalogo=aplicar_tipos_item_confirmados(p,{CHAVE:dict.fromkeys(codigos,"00")})
    dados=json.loads(p.salvar_json(tmp_path/"saida.json").read_text(encoding="utf-8"))
    assert len(dados["tipos_item_confirmados"][CHAVE])==18
    assert not dados["diagnostico_catalogo"]["catalogo_homologado"]
    assert dados["apto_gerar_txt"] is False
    assert (tmp_path/"transferencia.xml").read_bytes()==origem


def test_tipo_item_confirma_mesmo_com_data_entrada_ainda_pendente(tmp_path):
    (tmp_path / "transferencia.xml").write_bytes(xml())
    previa = montar_previa_sped_xml([tmp_path], CNPJ, "11/2026", "SP")
    # O protocolo confirma COD_SIT=00 mesmo com recebimento pendente.
    # O bloqueio da data permanece em DT_E_S e no inventario.
    assert previa.documentos[0].c100["COD_SIT"] == "00"
    assert previa.documentos[0].c100["DT_E_S"] == ""
    assert previa.inventario.documentos[0].situacao == "REVISAR_DATA_ENTRADA"
    codigos = codigos_revenda_transferencia(previa, CHAVE)
    resultado = aplicar_tipos_item_confirmados(
        previa, {CHAVE: dict.fromkeys(codigos, "00")}
    )
    assert resultado["qtd_itens_tipo_00_confirmados"] == 18
    assert not resultado["catalogo_homologado"]
    assert all(prod["TIPO_ITEM"] == "00" for prod in previa.produtos_0200)
    assert not previa.apto_gerar_txt


def test_descricao_unid_confirmada_preserva_tipo00_e_nao_homologa(tmp_path):
    from src.sped.gerador_xml_catalogo import aplicar_descricoes_unidades_confirmadas
    p=montar(tmp_path)
    codigos=codigos_revenda_transferencia(p,CHAVE)
    info=aplicar_descricoes_unidades_confirmadas(p,{"UNID":"UNIDADE"})
    p.diagnostico_catalogo=aplicar_tipos_item_confirmados(p,{CHAVE:dict.fromkeys(codigos,"00")})
    assert p.unidades_0190==[{"REG":"0190","UNID":"UNID","DESCR":"UNIDADE"}]
    assert p.diagnostico_catalogo["unidades_0190_descricao_pendente"] == []
    assert p.diagnostico_catalogo["qtd_descricoes_0190_confirmadas"] == 1
    assert p.diagnostico_catalogo["codigo_interno_conciliado"] is False
    assert p.diagnostico_catalogo["catalogo_homologado"] is False
    assert info["catalogo_homologado"] is False
    assert p.apto_gerar_txt is False
    dados=json.loads(p.salvar_json(tmp_path/"teste_saida.json").read_text(encoding="utf-8"))
    assert dados["descricoes_unidades_confirmadas"] == {"UNID":"UNIDADE"}


def test_descricao_unid_revisar_ou_unidade_desconhecida_rejeitada(tmp_path):
    from src.sped.gerador_xml_catalogo import aplicar_descricoes_unidades_confirmadas
    p=montar(tmp_path)
    for informadas in ({"UNID":"REVISAR"},{"UNID":""},{"CAIXA":"CAIXA"}):
        with pytest.raises(ValueError):
            aplicar_descricoes_unidades_confirmadas(p,informadas)
    assert p.unidades_0190[0]["DESCR"] == "REVISAR"


def test_diagnostico_reconhece_18_tipos_confirmados_mas_mantem_catalogo_bloqueado(tmp_path):
    from src.sped.gerador_xml_fechamento import diagnosticar_pre_fechamento
    p=montar(tmp_path)
    codigos=codigos_revenda_transferencia(p,CHAVE)
    p.diagnostico_catalogo=aplicar_tipos_item_confirmados(p,{CHAVE:dict.fromkeys(codigos,"00")})
    fechamento=diagnosticar_pre_fechamento(p)
    pend=next(x for x in fechamento.pendencias if x.codigo=="CATALOGO_NAO_CONFERIDO")
    assert "TIPO_ITEM confirmado" in pend.mensagem
    assert "descricao 0190" in pend.mensagem and "UNID" in pend.proxima_acao
    assert fechamento.pronto_para_txt is False


def test_0190_unidade_confirmada_mensagem_nao_diz_que_descricao_pendente(tmp_path):
    from src.sped.gerador_xml_fechamento import diagnosticar_pre_fechamento
    from src.sped.gerador_xml_catalogo import aplicar_descricoes_unidades_confirmadas
    p=montar(tmp_path)
    codigos=codigos_revenda_transferencia(p,CHAVE)
    aplicar_descricoes_unidades_confirmadas(p,{"UNID":"UNIDADE"})
    p.diagnostico_catalogo=aplicar_tipos_item_confirmados(p,{CHAVE:dict.fromkeys(codigos,"00")})
    fechamento=diagnosticar_pre_fechamento(p)
    pend=next(x for x in fechamento.pendencias if x.codigo=="CATALOGO_NAO_CONFERIDO")
    assert "descricoes 0190 confirmados" in pend.mensagem
    assert "catalogo interno ainda nao conciliado" in pend.mensagem
    assert "pendentes de homologacao" not in pend.mensagem
    assert "COD_ITEM" in pend.proxima_acao
    assert fechamento.pronto_para_txt is False


def test_catalogo_olist_compartilhado_18_skus_confere_sem_liberar_txt(tmp_path):
    from src.sped.gerador_xml_catalogo import (
        aplicar_descricoes_unidades_confirmadas,
        conferir_catalogo_olist_compartilhado,
    )
    p=montar(tmp_path)
    aplicar_descricoes_unidades_confirmadas(p, {"UNID":"UNIDADE"})
    codigos=codigos_revenda_transferencia(p,CHAVE)
    p.diagnostico_catalogo=aplicar_tipos_item_confirmados(
        p,{CHAVE:dict.fromkeys(codigos,"00")}
    )
    evidencia={
        "cnpj_estabelecimento":CNPJ,
        "origem":"OLIST_ERP_COMPARTILHADO",
        "filial_utiliza_mesmos_skus":True,
        "arquivo_fonte":"cadastro_olist.xls",
        "itens":{
            prod["COD_ITEM"]:{
                "ean":prod["COD_BARRA"],"ncm":prod["COD_NCM"],
                "cest":prod["CEST"],"unidade":"UN","situacao":"Ativo",
            } for prod in p.produtos_0200
        }
    }
    p.diagnostico_catalogo=conferir_catalogo_olist_compartilhado(p,evidencia)
    assert p.diagnostico_catalogo["qtd_skus_conciliados_olist"]==18
    assert p.diagnostico_catalogo["qtd_produtos_nao_conciliados_olist"]==0
    assert p.diagnostico_catalogo["codigo_interno_conciliado"] is True
    assert p.diagnostico_catalogo["catalogo_homologado"] is False
    assert p.apto_gerar_txt is False


def test_catalogo_olist_nao_aceita_outro_cnpj_ou_ean_falso(tmp_path):
    from src.sped.gerador_xml_catalogo import (
        aplicar_descricoes_unidades_confirmadas,
        conferir_catalogo_olist_compartilhado,
    )
    p=montar(tmp_path)
    aplicar_descricoes_unidades_confirmadas(p, {"UNID":"UNIDADE"})
    codigos=codigos_revenda_transferencia(p,CHAVE)
    p.diagnostico_catalogo=aplicar_tipos_item_confirmados(
        p,{CHAVE:dict.fromkeys(codigos,"00")}
    )
    evidencia={
        "cnpj_estabelecimento":"11111111000111",
        "origem":"OLIST_ERP_COMPARTILHADO",
        "filial_utiliza_mesmos_skus":True,
        "arquivo_fonte":"catalogo.xls",
        "itens":{},
    }
    with pytest.raises(ValueError):
        conferir_catalogo_olist_compartilhado(p,evidencia)
    evidencia["cnpj_estabelecimento"]=CNPJ
    evidencia["itens"]={prod["COD_ITEM"]:{
        "ean":"CODIGO_ERRADO","ncm":prod["COD_NCM"],"cest":prod["CEST"],
        "unidade":"UN","situacao":"Ativo"
    } for prod in p.produtos_0200}
    diag=conferir_catalogo_olist_compartilhado(p,evidencia)
    assert diag["qtd_skus_conciliados_olist"]==0
    assert diag["qtd_produtos_nao_conciliados_olist"]==18
    assert diag["catalogo_homologado"] is False
