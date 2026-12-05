"""Triagem assistida dos blocos, sempre sem homologacao PVA."""
import pytest
from src.sped.gerador_xml_aplicabilidade_blocos import (
    analisar_aplicabilidade_blocos, formatar_painel_aplicabilidade,
)
CNPJ="68119724000273"
MES="11/2026"

def analisar(uf="SP",dados=None):
    return analisar_aplicabilidade_blocos(cnpj=CNPJ,competencia=MES,uf=uf,declaracoes=dados)

def test_sp_bloco_b_estrutural_e_demais_pendentes():
    x=analisar()
    assert x["blocos"]["B"]["registros_estrutura_candidatos"]==["|B001|1|","|B990|2|"]
    assert x["blocos_pendentes"]==["G","H","K","1"]
    assert x["revisao_completa"] is False
    assert x["apto_pva"] is False

def test_df_bloco_b_exige_revisao():
    x=analisar("DF")
    assert "B" in x["blocos_pendentes"]
    assert x["blocos"]["B"]["situacao"]=="PENDENTE"

def test_declaracoes_nao_geram_registros_fiscais():
    x=analisar(dados={
        "cnpj_empresa":CNPJ,"competencia":MES,"uf":"SP","origem":"DECLARADO_PELO_USUARIO",
        "blocos":{
            "G":{"revisado":True,"situacao":"SEM_CIAP_CONFIRMADO","referencia":"Relatorio de ativo imobilizado 11/2026"},
            "H":{"revisado":True,"situacao":"INVENTARIO_A_ESCRITURAR","referencia":"Inventario apurado pela contabilidade"},
            "K":{"revisado":True,"situacao":"RCPE_NAO_EXIGIVEL","referencia":"Analise fiscal da obrigatoriedade RCPE"},
            "1":{"revisado":True,"situacao":"SEM_REGISTROS_ADICIONAIS","referencia":"Revisao documental 11/2026"},
        },
    })
    assert x["revisao_completa"] is True
    assert x["blocos_com_registros_a_escriturar"]==["H"]
    assert x["blocos"]["H"]["registros_estrutura_candidatos"]==[]
    assert "INVENTARIO_A_ESCRITURAR" in formatar_painel_aplicabilidade(x)
    assert x["apto_transmitir"] is False

@pytest.mark.parametrize("mutacao",[
    {"cnpj_empresa":"9"*14},
    {"competencia":"10/2026"},
    {"uf":"MG"},
])
def test_outra_empresa_periodo_uf_rejeitados(mutacao):
    d={"cnpj_empresa":CNPJ,"competencia":MES,"uf":"SP","origem":"DECLARADO_PELO_USUARIO","blocos":{}}
    d.update(mutacao)
    with pytest.raises(ValueError):
        analisar(dados=d)

def test_ausencia_xml_nao_confirma_ausencia_inventario():
    assert analisar()["blocos"]["H"]["situacao"]=="PENDENTE"

def test_fora_df_nao_permite_declarar_iss_b():
    with pytest.raises(ValueError):
        analisar(dados={"cnpj_empresa":CNPJ,"competencia":MES,"uf":"SP",
                        "origem":"DECLARADO_PELO_USUARIO",
                        "blocos":{"B":{"revisado":True,"situacao":"ISS_SEM_MOVIMENTO_REVISADO",
                                       "referencia":"Declaracao de ISS sem movimento"}}})
