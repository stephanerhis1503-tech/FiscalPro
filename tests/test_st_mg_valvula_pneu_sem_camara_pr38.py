"""Regressao: valvula de pneu sem camara nao e valvula de canalizacao.

Todos os cenarios sao somente leitura e nao aprovam CEST/MVA.
"""
from src.services.icms_st_mg_service import ICMSSTMGService


def _ctx(aplicacao="PEÇA/COMPONENTE/ACESSÓRIO DE MOTO"):
    return {
        "uf_origem": "MG",
        "uf_destino": "MG",
        "operacao": "ENTRADA",
        "finalidade": "REVENDA",
        "finalidade_automotiva": aplicacao,
    }


def test_valvula_roda_sem_camara_nao_confirma_cest_construcao():
    r = ICMSSTMGService.analisar(
        "84818099", contexto=_ctx(), descricao="VALVULA PARA RODA SEM CAMARA ARO 14 UNIVERSAL",
    )
    assert r["decisao_st"] == "CONDICIONAL"
    assert r["confirmado"] is False
    assert r["exige_revisao"] is True
    assert r["cest"] == ""
    assert r["cest_sugerido"] == "01.999.00"
    assert r["mva_original"] is None
    assert r["mva_sugerida"] is None
    assert "10.079.00" in r["status"]
    assert "40%" in r["observacao"]


def test_valvula_roda_sem_camara_sem_finalidade_automotiva_nao_sugere_residual():
    r = ICMSSTMGService.analisar(
        "84818099",
        contexto=_ctx("NÃO INFORMADA — MANTER CONDICIONAL"),
        descricao="VALVULA PARA RODA SEM CAMARA ARO 14 UNIVERSAL",
    )
    assert r["confirmado"] is False
    assert r["cest"] == ""
    assert r["cest_sugerido"] == ""
    assert r["mva_original"] is None


def test_regex_requer_pneu_ou_roda_e_sem_camara():
    assert ICMSSTMGService._descricao_valvula_pneu_sem_camara(
        "VALVULA PARA RODA SEM CAMARA ARO 14 UNIVERSAL"
    )
    assert not ICMSSTMGService._descricao_valvula_pneu_sem_camara(
        "VALVULA DE ESFERA PARA AGUA"
    )
    assert not ICMSSTMGService._descricao_valvula_pneu_sem_camara(
        "VALVULA DE RETENCAO PARA CANALIZACAO"
    )
    assert not ICMSSTMGService._descricao_valvula_pneu_sem_camara(
        "VALVULA DE PNEU COM CAMARA"
    )


def test_nao_extrapolar_outro_ncm():
    assert not ICMSSTMGService._descricao_valvula_pneu_sem_camara("VALVULA DE MOTOR")
