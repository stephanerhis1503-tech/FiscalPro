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


def test_lote_revisa_blocos_sem_presumir_ausencias():
    from src.sped.gerador_xml_aplicabilidade_blocos import preparar_revisao_blocos_lote
    origem = {
        "cnpj_empresa": CNPJ, "competencia": MES, "uf": "SP",
        "origem": "DECLARADO_PELO_USUARIO", "blocos": {},
    }
    revisado = preparar_revisao_blocos_lote(
        origem,
        {
            "G": {"opcao": "1", "referencia": "CIAP conferido no balancete"},
            "H": {"opcao": "2", "referencia": "Inventario apurado pela contabilidade"},
            "K": {"opcao": "1", "referencia": "Enquadramento RCPE revisado"},
            "1": {"opcao": "1", "referencia": "Informacoes adicionais verificadas",
                  "confirmacao_1010": True},
        },
        conferencia_confirmada=True,
    )
    assert origem["blocos"] == {}
    assert revisado["blocos"]["G"]["situacao"] == "SEM_CIAP_CONFIRMADO"
    assert revisado["blocos"]["H"]["situacao"] == "INVENTARIO_A_ESCRITURAR"
    assert len(revisado["blocos"]["1"]["indicadores_1010"]) == 13
    assert set(revisado["blocos"]["1"]["indicadores_1010"].values()) == {"N"}
    assert analisar(dados=revisado)["blocos_com_registros_a_escriturar"] == ["H"]


def test_lote_1010_exige_confirmacao_e_nao_aplica_parcial():
    from src.sped.gerador_xml_aplicabilidade_blocos import preparar_revisao_blocos_lote
    origem = {
        "cnpj_empresa": CNPJ, "competencia": MES, "uf": "SP",
        "origem": "DECLARADO_PELO_USUARIO", "blocos": {},
    }
    with pytest.raises(ValueError, match="13 indicadores"):
        preparar_revisao_blocos_lote(
            origem, {
                "G": {"opcao": "1", "referencia": "CIAP conferido no balancete"},
                "1": {"opcao": "1", "referencia": "Revisao do Bloco 1"},
            }, conferencia_confirmada=True,
        )
    assert origem["blocos"] == {}


def test_lote_nunca_salva_sem_aceite_documental():
    from src.sped.gerador_xml_aplicabilidade_blocos import preparar_revisao_blocos_lote
    origem = {
        "cnpj_empresa": CNPJ, "competencia": MES, "uf": "SP",
        "origem": "DECLARADO_PELO_USUARIO", "blocos": {},
    }
    with pytest.raises(ValueError, match="Confirme"):
        preparar_revisao_blocos_lote(
            origem, {"G": {"opcao": "1", "referencia": "CIAP conferido"}},
        )
    assert origem["blocos"] == {}


def test_lote_preserva_nao_selecionados_e_permite_remocao():
    from src.sped.gerador_xml_aplicabilidade_blocos import preparar_revisao_blocos_lote
    origem = {
        "cnpj_empresa": CNPJ, "competencia": MES, "uf": "SP",
        "origem": "DECLARADO_PELO_USUARIO",
        "blocos": {
            "G": {"situacao": "SEM_CIAP_CONFIRMADO", "revisado": True,
                  "referencia": "Balancete de ativo imobilizado"},
            "H": {"situacao": "SEM_INVENTARIO_EXIGIVEL", "revisado": True,
                  "referencia": "Inventario revisado pela contabilidade"},
        },
    }
    novo = preparar_revisao_blocos_lote(
        origem, {"G": {"opcao": "REMOVER"}}, conferencia_confirmada=True,
    )
    assert "G" not in novo["blocos"]
    assert novo["blocos"]["H"] == origem["blocos"]["H"]
    assert "G" in analisar(dados=novo)["blocos_pendentes"]


def test_sp_1601_dispensado_impede_ind_cart_s():
    from src.sped.gerador_xml_aplicabilidade_blocos import preparar_indicadores_1010
    from src.sped.gerador_xml_blocos_estrutura import CAMPOS_1010
    base = {
        "cnpj_empresa": CNPJ, "competencia": "12/2026", "uf": "SP",
        "origem": "DECLARADO_PELO_USUARIO",
        "blocos": {"1": {
            "situacao": "REGISTROS_ADICIONAIS_A_ESCRITURAR",
            "revisado": True, "referencia": "Conferencia documental do bloco 1",
        }},
    }
    indicadores = {campo: "N" for campo in CAMPOS_1010}
    indicadores["IND_CART"] = "S"
    with pytest.raises(ValueError, match="1601 dispensado"):
        preparar_indicadores_1010(
            base, indicadores, referencia="Conferencia documental SP",
            conferencia_confirmada=True,
        )
    assert "indicadores_1010" not in base["blocos"]["1"]


def test_sp_1010_aceita_ind_cart_n_sem_encerrar_bloco_1():
    from src.sped.gerador_xml_aplicabilidade_blocos import preparar_indicadores_1010
    from src.sped.gerador_xml_blocos_estrutura import CAMPOS_1010
    base = {
        "cnpj_empresa": CNPJ, "competencia": "12/2026", "uf": "SP",
        "origem": "DECLARADO_PELO_USUARIO",
        "blocos": {
            "1": {"situacao": "REGISTROS_ADICIONAIS_A_ESCRITURAR",
                  "revisado": True, "referencia": "Bloco 1 conferido em dezembro"},
        },
    }
    indicadores = {campo: "N" for campo in CAMPOS_1010}
    atualizado = preparar_indicadores_1010(
        base, indicadores, referencia="Conferencia do 1010 com dados do periodo",
        conferencia_confirmada=True,
    )
    assert atualizado["blocos"]["1"]["indicadores_1010"]["IND_CART"] == "N"
    assert atualizado["blocos"]["1"]["situacao"] == "REGISTROS_ADICIONAIS_A_ESCRITURAR"
    assert "indicadores_1010" not in base["blocos"]["1"]


def test_1010_nao_aceita_pendencias_ou_aprovacao_implicitamente():
    from src.sped.gerador_xml_aplicabilidade_blocos import preparar_indicadores_1010
    from src.sped.gerador_xml_blocos_estrutura import CAMPOS_1010
    base = {
        "cnpj_empresa": CNPJ, "competencia": "12/2026", "uf": "SP",
        "origem": "DECLARADO_PELO_USUARIO",
        "blocos": {
            "1": {"situacao": "REGISTROS_ADICIONAIS_A_ESCRITURAR",
                  "revisado": True, "referencia": "Bloco 1 conferido em dezembro"},
        },
    }
    valores = {campo: "N" for campo in CAMPOS_1010}
    with pytest.raises(ValueError, match="Confirme"):
        preparar_indicadores_1010(base, valores, referencia="Conferencia do 1010")
    valores.pop("IND_FORM")
    with pytest.raises(ValueError, match="13 indicadores"):
        preparar_indicadores_1010(
            base, valores, referencia="Conferencia do 1010",
            conferencia_confirmada=True,
        )


def test_1010_conclusao_assistida_sem_registros_na_mesma_etapa():
    from src.sped.gerador_xml_aplicabilidade_blocos import preparar_indicadores_1010
    from src.sped.gerador_xml_blocos_estrutura import CAMPOS_1010
    origem = {
        "cnpj_empresa": CNPJ, "competencia": "12/2026", "uf": "SP",
        "origem": "DECLARADO_PELO_USUARIO",
        "blocos": {"1": {"situacao": "REGISTROS_ADICIONAIS_A_ESCRITURAR",
                         "revisado": True, "referencia": "Conferencia bloco 1"}},
    }
    respostas = {campo: "N" for campo in CAMPOS_1010}
    resultado = preparar_indicadores_1010(
        origem, respostas, referencia="Conferencia documental 1010 dezembro",
        conferencia_confirmada=True, sem_registros_adicionais_confirmado=True,
    )
    assert resultado["blocos"]["1"]["situacao"] == "SEM_REGISTROS_ADICIONAIS"
    assert resultado["blocos"]["1"]["indicadores_1010"] == respostas
    assert origem["blocos"]["1"]["situacao"] == "REGISTROS_ADICIONAIS_A_ESCRITURAR"


def test_1010_nao_conclui_bloco_1_quando_existe_indicador_sim():
    from src.sped.gerador_xml_aplicabilidade_blocos import preparar_indicadores_1010
    from src.sped.gerador_xml_blocos_estrutura import CAMPOS_1010
    origem = {
        "cnpj_empresa": CNPJ, "competencia": "12/2026", "uf": "SP",
        "origem": "DECLARADO_PELO_USUARIO",
        "blocos": {"1": {"situacao": "REGISTROS_ADICIONAIS_A_ESCRITURAR",
                         "revisado": True, "referencia": "Conferencia bloco 1"}},
    }
    respostas = {campo: "N" for campo in CAMPOS_1010}
    respostas["IND_EXP"] = "S"
    with pytest.raises(ValueError, match="indicador S"):
        preparar_indicadores_1010(
            origem, respostas, referencia="Conferencia documental 1010 dezembro",
            conferencia_confirmada=True, sem_registros_adicionais_confirmado=True,
        )
    resultado = preparar_indicadores_1010(
        origem, respostas, referencia="Conferencia documental 1010 dezembro",
        conferencia_confirmada=True,
    )
    assert resultado["blocos"]["1"]["situacao"] == "REGISTROS_ADICIONAIS_A_ESCRITURAR"
