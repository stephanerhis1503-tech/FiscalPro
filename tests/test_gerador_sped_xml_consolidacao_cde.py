"""Mesma auditoria C/D/E na tela, painel e montagem; fontes imutaveis."""
from copy import deepcopy

from src.sped.gerador_xml_consolidacao_cde import (
    consolidar_auditoria_com_correcoes, formatar_consolidacao_cde,
)
from src.sped.gerador_xml_montagem_integrada import diagnosticar_montagem_integrada
from src.sped.gerador_xml_correcoes_cde import criar_correcao_cde
from tests.test_gerador_sped_xml_correcoes_cde import _origem
from tests.test_gerador_sped_xml_montagem_integrada import declaracoes


def _com_ajuste():
    p = _origem()
    item = criar_correcao_cde(
        p, registro="D190", chave="4" * 44, indice=0,
        campo="VL_ICMS", valor="0.00",
        referencia="Documentacao CT-e analisada em novembro",
        justificativa="Valor zero confirmado apenas na memoria documental",
    )
    p["correcoes_cde_documentadas"] = {
        "cnpj_empresa": p["cnpj"], "competencia": p["competencia"],
        "origem": "DECLARADO_PELO_USUARIO", "itens": [item],
    }
    return p


def test_consolidacao_compara_mesmo_documento_sem_editar_fonte():
    p = _com_ajuste()
    original = deepcopy(p)
    copia, resumo = consolidar_auditoria_com_correcoes(p)
    assert resumo["correcoes_aplicadas_memoria"] == 1
    assert resumo["correcoes_bloqueadas"] == 0
    assert copia["transportes_d100"][0]["d190"][0]["VL_ICMS"] == "0.00"
    assert p == original
    assert resumo["achados_remanescentes"] <= resumo["achados_originais"]
    assert resumo["apto_pva"] is False
    assert "PENDENCIAS AINDA ABERTAS" in formatar_consolidacao_cde(resumo)


def test_correcao_obsoleta_fica_no_painel_com_bloqueio():
    p = _com_ajuste()
    p["transportes_d100"][0]["d190"][0]["CFOP"] = "1353"
    copia, resumo = consolidar_auditoria_com_correcoes(p)
    assert resumo["correcoes_aplicadas_memoria"] == 0
    assert resumo["correcoes_bloqueadas"] == 1
    assert copia["transportes_d100"][0]["d190"][0]["VL_ICMS"] == "REVISAR_CREDITO"
    assert "CORRECOES BLOQUEADAS" in formatar_consolidacao_cde(resumo)


def test_montagem_e_consolidacao_contam_mesmos_bloqueios_cde():
    p = declaracoes(_com_ajuste())
    _, consolidada = consolidar_auditoria_com_correcoes(p)
    integrada = diagnosticar_montagem_integrada(p)
    assert integrada["auditoria_cde_bloqueios"] == consolidada["bloqueios_remanescentes"]
    assert integrada["auditoria_cde_revisoes"] == consolidada["revisoes_remanescentes"]
    assert integrada["correcoes_cde_aplicadas_memoria"] == consolidada["correcoes_aplicadas_memoria"]
    assert not integrada["apto_transmitir"]


def test_retirada_de_correcao_reabre_pendencia():
    p = _com_ajuste()
    _, com = consolidar_auditoria_com_correcoes(p)
    p["correcoes_cde_documentadas"]["itens"] = []
    _, sem = consolidar_auditoria_com_correcoes(p)
    assert sem["correcoes_aplicadas_memoria"] == 0
    assert sem["achados_remanescentes"] >= com["achados_remanescentes"]
