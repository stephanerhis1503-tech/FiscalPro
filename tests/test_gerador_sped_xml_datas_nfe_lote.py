"""NF-e por CFOP/dia: sugestoes exigem confirmacao documental."""
from pathlib import Path

from src.sped.gerador_xml_datas_nfe_lote import agrupar_datas_nfe_entrada_emissao
from src.sped.gerador_xml_inventario import DocumentoXML

def doc(chave, *, modelo="55", direcao="ENTRADA", cfops=None,
        emissao="2026-12-08T10:00:00-03:00",
        situacao="AUTORIZADA", data=""):
    return DocumentoXML(
        chave=chave, modelo=modelo, numero="1", serie="2",
        emissao=emissao, emitente="68119724000273", destinatario="",
        valor="100.00", direcao=direcao, situacao=situacao,
        origem="/tmp/nota.xml", cfops_documento=cfops or ["1949"],
        data_entrada_efetiva=data,
    )

def test_grupos_separam_por_cfop_data_e_ignoram_documentos_inelegiveis():
    a=doc("1"*44)
    b=doc("2"*44)
    c=doc("3"*44,cfops=["2907"])
    d=doc("4"*44,emissao="2026-12-09T15:00:00-03:00")
    ign=[doc("5"*44,modelo="57"),doc("6"*44,direcao="SAIDA"),
         doc("7"*44,situacao="REVISAR_STATUS_101"),
         doc("8"*44,data="2026-12-08"),
         doc("9"*44,cfops=["1949","2907"]),
         doc("a"*44,emissao="2026-11-30T10:00:00-03:00")]
    arr=[a,b,c,d,*ign]
    result=agrupar_datas_nfe_entrada_emissao(arr,"12/2026")
    assert len(result)==3
    assert result[("1949","08/12/2026")]=={"1"*44:"08/12/2026","2"*44:"08/12/2026"}
    assert result[("2907","08/12/2026")]=={"3"*44:"08/12/2026"}
    assert result[("1949","09/12/2026")]=={"4"*44:"09/12/2026"}
    assert all(item.data_entrada_efetiva=="" for item in arr[:4])
    assert agrupar_datas_nfe_entrada_emissao(arr,"12/2026",{"1"*44:"09/12/2026"})[("1949","08/12/2026")]=={"2"*44:"08/12/2026"}

def test_competencia_invalida_bloqueia():
    import pytest
    with pytest.raises(ValueError,match="Competencia"):
        agrupar_datas_nfe_entrada_emissao([],"13/2026")
