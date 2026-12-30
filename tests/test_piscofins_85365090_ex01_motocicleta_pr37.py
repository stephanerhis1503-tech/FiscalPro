"""Regressao do EX 01 de 85365090 em interruptores de motocicleta.

Nao altera XML, SPED, ficha, cadastro nem banco de dados.
"""
from src.services.piscofins_monofasico_service import PISCOFINSMonofasicoService as Service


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
DESCRICAO = "CHAVE DE LUZ COM 10 FIOS TITAN150 FAN150"


def test_chave_luz_moto_nao_monofasica_quando_ex_nao_informado():
    r = Service.analisar("85365090", CONTEXTO, DESCRICAO)
    assert r["status"] == "NÃO ENQUADRADO"
    assert r["exclusao_confirmada"] is True
    assert r["confirmado"] is False
    assert r["cst_pis"] == ""
    assert r["cst_cofins"] == ""
    assert r["destinacao_identificada"] == "MOTOCICLETA (87.11)"


def test_chave_luz_moto_com_ex01_incorreto_vai_para_revisao_sem_zero():
    r = Service.analisar("85365090", CONTEXTO, DESCRICAO, ex_tipi="01")
    assert r["status"] == "REVISAR INCOMPATIBILIDADE EX TIPI"
    assert r["confirmado"] is False
    assert r["exclusao_confirmada"] is False
    assert r["exige_revisao"] is True
    assert not r["cst_pis"] and not r["cst_cofins"]


def test_ex01_sem_contexto_moto_preserva_validacao_original():
    contexto = {**CONTEXTO, "operacao": "SAÍDA", "finalidade_automotiva": "NÃO INFORMADA — MANTER CONDICIONAL"}
    r = Service.analisar("85365090", contexto, "INTERRUPTOR 24V ONIBUS", ex_tipi="01")
    assert r["confirmado"] is True
    assert r["cst_pis"] == "04"
    assert r["cst_cofins"] == "04"


def test_ex01_nao_informado_e_sem_aplicacao_identificada_continua_condicional():
    contexto = {**CONTEXTO, "finalidade_automotiva": "NÃO INFORMADA — MANTER CONDICIONAL"}
    r = Service.analisar("85365090", contexto, "INTERRUPTOR", ex_tipi="")
    assert r["confirmado"] is False
    assert r["exclusao_confirmada"] is False
    assert r["exige_revisao"] is True


def test_saida_chave_luz_moto_nao_recebe_cst04():
    contexto = {**CONTEXTO, "operacao": "SAÍDA"}
    r = Service.analisar("85365090", contexto, DESCRICAO)
    assert r["exclusao_confirmada"] is True
    assert not r["cst_pis"]
    assert not r["cst_cofins"]


def test_ex01_moto_excluido_nao_mostra_cst04_ou_zero_na_ficha():
    from src.services.consulta_oficial_service import ConsultaOficialService

    resultado_mono = Service.analisar("85365090", CONTEXTO, DESCRICAO)
    exibicao = ConsultaOficialService.piscofins_para_exibicao({
        "ncm_confirmado": True,
        "piscofins_monofasico": resultado_mono,
        "piscofins_nacional": {
            "status": "SUGESTAO CONDICIONAL",
            "sugestao_cst_pis": "50",
            "sugestao_cst_cofins": "50",
            "sugestao_aliquota_pis": 1.65,
            "sugestao_aliquota_cofins": 7.6,
        },
    })
    assert exibicao.get("condicional_ex_tipi") is not True
    assert exibicao.get("monofasico_excluido") is True
    assert exibicao.get("cst_pis") != "04"
    assert exibicao.get("cst_cofins") != "04"
    assert exibicao.get("sugerido") is True


def test_ex01_conflitante_nao_mostra_zero_nem_sugere_regra_normal():
    from src.services.consulta_oficial_service import ConsultaOficialService

    resultado_mono = Service.analisar("85365090", CONTEXTO, DESCRICAO, ex_tipi="01")
    exibicao = ConsultaOficialService.piscofins_para_exibicao({
        "ncm_confirmado": True,
        "piscofins_monofasico": resultado_mono,
        "piscofins_nacional": {
            "status": "SUGESTAO CONDICIONAL",
            "sugestao_cst_pis": "50",
            "sugestao_cst_cofins": "50",
        },
    })
    assert exibicao.get("condicional_ex_tipi") is False
    assert exibicao.get("confirmado") is False
    assert exibicao.get("sugerido") is False
    assert exibicao.get("cst_pis") == ""
    assert exibicao.get("cst_cofins") == ""
    assert exibicao.get("aliquota_pis") is None
    assert exibicao.get("aliquota_cofins") is None
    assert "INCOMPATIBILIDADE" in exibicao.get("status", "")


def test_ex01_sem_confirmacao_permanece_pendente_na_exibicao():
    from src.services.consulta_oficial_service import ConsultaOficialService

    contexto = {**CONTEXTO, "finalidade_automotiva": "NÃO INFORMADA — MANTER CONDICIONAL"}
    resultado_mono = Service.analisar("85365090", contexto, "INTERRUPTOR", ex_tipi="")
    exibicao = ConsultaOficialService.piscofins_para_exibicao({
        "piscofins_monofasico": resultado_mono,
        "piscofins_nacional": {},
    })
    assert exibicao.get("condicional_ex_tipi") is True
    assert exibicao.get("confirmado") is False
    assert exibicao.get("cst_pis") == ""
