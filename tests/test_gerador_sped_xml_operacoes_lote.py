"""Conferencia por CFOP e por chave sem assumir creditos ou datas."""
from copy import deepcopy
from src.sped.gerador_xml_operacoes_lote import formatar_resumo_operacoes_lote, resumir_operacoes_lote
from src.sped.gerador_xml_triagem_pendencias import triagem_prioritaria_efd

CNPJ = "68119724000273"

def _doc(key, sentido, cfop, refs=(), data=""):
    return {"chave": key, "c100": {"IND_OPER": sentido, "DT_E_S": data},
            "c190": [{"CFOP": cfop}], "referencias_nfe": list(refs)}

def _preview():
    return {
        "cnpj": CNPJ, "competencia": "12/2026", "uf": "SP",
        "documentos": [
            _doc("1"*44, "0", "1949", ["2"*44]),
            _doc("3"*44, "1", "6106", ["1"*44]),
            _doc("4"*44, "1", "5949", ["1"*44]),
            _doc("5"*44, "1", "6905", ["1"*44]),
        ],
        "transportes_d100": [
            {"chave": "6"*44, "d100": {"DT_A_P": ""}, "nfe_referenciadas": ["3"*44]}
        ],
        "resumo": {"nfe_referenciadas_fora_lote": ["2"*44]},
    }

def test_operacoes_lote_nao_modificam_documentos():
    preview = _preview()
    original = deepcopy(preview)
    r = resumir_operacoes_lote(preview)
    assert preview == original
    assert r["ctes_identificados"] == 1
    assert r["nfe_saida_com_cte"] == 1
    assert r["nfe_saida_sem_cte"] == 2
    assert r["nfe_entrada_sem_data"] == 1
    assert r["cte_sem_data"] == 1
    assert r["referencias_fora_lote"] == 1
    assert {x["cfop"]: (x["com_cte"], x["sem_cte"]) for x in r["saidas_por_cfop"]} == {
        "6106": (1, 0), "5949": (0, 1), "6905": (0, 1)
    }
    assert r["datas_confirmadas_automaticamente"] is False
    assert r["credito_apropriado"] is False
    assert r["apto_transmitir"] is False
    assert "CT-e: 1" in formatar_resumo_operacoes_lote(r)

def test_triagem_sem_resumo_cte_nao_mostra_zero():
    p = _preview()
    painel = {"cnpj": CNPJ, "competencia": "12/2026", "uf": "SP",
              "pendencias_fiscais": [], "pendencias_estruturais": [],
              "pendencias_campos": {}, "bloqueios_fiscais": 0,
              "bloqueios_estruturais": 0, "campos_pendentes": 0,
              "auditoria_cde": {"bloqueios_remanescentes": 0,
                                "correcoes_aplicadas_memoria": 0,
                                "detalhes_correcoes_bloqueadas": []}}
    triagem = triagem_prioritaria_efd(p, painel)
    assert triagem["ctes_no_lote"] == 1
    assert triagem["operacoes_lote"]["nfe_saida_sem_cte"] == 2


def test_triagem_sem_resumo_nao_esconde_referencias_ou_falta_de_vinculo():
    p = _preview()
    painel = {"cnpj": CNPJ, "competencia": "12/2026", "uf": "SP",
              "pendencias_fiscais": [], "pendencias_estruturais": [],
              "pendencias_campos": {}, "bloqueios_fiscais": 0,
              "bloqueios_estruturais": 0, "campos_pendentes": 0,
              "auditoria_cde": {"bloqueios_remanescentes": 0,
                                "correcoes_aplicadas_memoria": 0,
                                "detalhes_correcoes_bloqueadas": []}}
    p.pop("resumo")
    triagem = triagem_prioritaria_efd(p, painel)
    assert triagem["referencias_nfe_fora_lote"] == 1
    assert triagem["nfe_sem_cte_no_lote"] == 2
    assert triagem["ctes_no_lote"] == 1


def test_triagem_diferenca_entre_resumo_e_chaves_sinalizada():
    p = _preview()
    p["resumo"] = {
        "nfe_referenciadas_fora_lote": [],
        "transportes_cte": {"qtd_ctes": 1,
            "nfes_sem_cte_correspondente_no_lote": []},
    }
    painel = {"cnpj": CNPJ, "competencia": "12/2026", "uf": "SP",
              "pendencias_fiscais": [], "pendencias_estruturais": [],
              "pendencias_campos": {}, "bloqueios_fiscais": 0,
              "bloqueios_estruturais": 0, "campos_pendentes": 0,
              "auditoria_cde": {"bloqueios_remanescentes": 0,
                                "correcoes_aplicadas_memoria": 0,
                                "detalhes_correcoes_bloqueadas": []}}
    triagem = triagem_prioritaria_efd(p, painel)
    assert triagem["referencias_nfe_fora_lote"] == 0
    assert triagem["nfe_sem_cte_no_lote"] == 0
    assert len(triagem["divergencias_resumo_conciliacao"]) == 2
