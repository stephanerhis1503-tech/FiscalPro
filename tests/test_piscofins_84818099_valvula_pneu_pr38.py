"""PIS/Cofins do NCM 84818099: nao aplicar Ex TIPI de outros produtos.

Estes testes nao alteram cadastro, banco, XML ou SPED.
"""
from src.services.piscofins_monofasico_service import PISCOFINSMonofasicoService
from src.services.consulta_oficial_service import ConsultaOficialService


CONTEXTO = {
    "empresa": "Mega Motos Trilha",
    "regime": "LUCRO REAL",
    "operacao": "ENTRADA",
    "finalidade": "REVENDA",
    "finalidade_automotiva": "PEÇA/COMPONENTE/ACESSÓRIO DE MOTO",
    "uf_origem": "MG",
    "uf_destino": "MG",
    "data_operacao": "2026-12-22",
}
DESCRICAO = "VALVULA PARA RODA SEM CAMARA ARO 14 UNIVERSAL"


def test_valvula_pneu_fora_dos_ex_sem_ex_declarado():
    r = PISCOFINSMonofasicoService.analisar("84818099", CONTEXTO, DESCRICAO)
    assert r["status"] == "NÃO ENQUADRADO"
    assert r["exclusao_confirmada"] is True
    assert r["confirmado"] is False
    assert r["cst_pis"] == ""
    assert r["cst_cofins"] == ""


def test_ex_01_conflitante_nao_confirma_zero():
    r = PISCOFINSMonofasicoService.analisar("84818099", CONTEXTO, DESCRICAO, ex_tipi="01")
    assert r["status"] == "REVISAR INCOMPATIBILIDADE EX TIPI"
    assert r["exclusao_confirmada"] is False
    assert r["confirmado"] is False
    assert not r["cst_pis"] and not r["cst_cofins"]


def test_ex_02_conflitante_nao_confirma_zero():
    r = PISCOFINSMonofasicoService.analisar("84818099", CONTEXTO, DESCRICAO, ex_tipi="02")
    assert r["status"] == "REVISAR INCOMPATIBILIDADE EX TIPI"
    assert r["confirmado"] is False


def test_sem_descricao_e_sem_aplicacao_continua_condicional():
    ctx = {**CONTEXTO, "finalidade_automotiva": "NÃO INFORMADA — MANTER CONDICIONAL"}
    r = PISCOFINSMonofasicoService.analisar("84818099", ctx, "VALVULA", ex_tipi="")
    assert r["exclusao_confirmada"] is False
    assert r["confirmado"] is False


def test_ficha_nao_exibe_aliquota_zero_para_valvula_pneu():
    mono = PISCOFINSMonofasicoService.analisar("84818099", CONTEXTO, DESCRICAO)
    result = ConsultaOficialService.piscofins_para_exibicao({
        "ncm_confirmado": True,
        "piscofins_monofasico": mono,
        "piscofins_nacional": {
            "status": "SUGESTÃO CONDICIONAL",
            "sugestao_cst_pis": "50",
            "sugestao_cst_cofins": "50",
            "sugestao_aliquota_pis": 1.65,
            "sugestao_aliquota_cofins": 7.60,
        },
    })
    assert result.get("condicional_ex_tipi") is not True
    assert result.get("monofasico_excluido") is True
    assert result.get("cst_pis") != "04"
    assert result.get("cst_cofins") != "04"


def test_ex_conflitante_nao_promove_regra_normal_automaticamente():
    mono = PISCOFINSMonofasicoService.analisar("84818099", CONTEXTO, DESCRICAO, ex_tipi="02")
    result = ConsultaOficialService.piscofins_para_exibicao({
        "piscofins_monofasico": mono,
        "piscofins_nacional": {
            "sugestao_cst_pis": "50", "sugestao_cst_cofins": "50",
        },
    })
    assert result.get("confirmado") is False
    assert result.get("sugerido") is False
    assert result.get("condicional_ex_tipi") is False
    assert not result.get("cst_pis")
    assert not result.get("cst_cofins")
