"""Demonstrativo integrado de ICMS proprio sem credito fiscal presumido."""
from copy import deepcopy

import pytest

from src.sped.gerador_xml_apuracao import ConfirmacoesICMSXML
from src.sped.gerador_xml_apuracao_automatica import (
    preparar_apuracao_automatica, registrar_propostas_apuracao,
    formatar_apuracao_automatica,
)
from tests.test_gerador_sped_xml_txt_rascunho import previa as previa_base

CNPJ = "68119724000273"
REF_DEBITO = "Conciliacao fiscal C100 C190 de todas as saidas do periodo"
REF_AJUSTES = "Conferencia fiscal dos ajustes E111 e livros de ICMS do periodo"


def _previsao():
    p = previa_base()
    p["documentos"][1]["c100"].update({
        "CHV_NFE": "1" * 44, "COD_SIT": "00",
    })
    p["documentos"][1]["chave"] = "1" * 44
    p["documentos"][1]["c190"][0]["REG"] = "C190"
    p["documentos"][1]["c190"][0]["VL_ICMS"] = "15.60"
    p["documentos"][0]["c100"]["IND_OPER"] = "0"
    p["confirmacoes_bloco_e"] = {
        "cnpj_empresa": CNPJ, "competencia": p["competencia"],
        "origem": "DECLARADO_PELO_USUARIO",
        "ajustes_e111": [], "obrigacoes_e116": [],
        "revisao_ajustes_e111_confirmada": False,
        "revisao_obrigacoes_e116_confirmada": False,
    }
    p["memoria_pre_apuracao_e110"] = {
        "cnpj": CNPJ, "competencia": p["competencia"],
        "total_icms_c190_saidas_xml": "15.60",
        "credito_potencial_cte_condicionado": "9999.99",
    }
    return p


def test_painel_mostra_debito_e_nao_transforma_cte_em_credito():
    p = _previsao()
    original = deepcopy(p)
    r = preparar_apuracao_automatica(p)
    assert r["debito_documental_c100_c190"] == "15.60"
    assert r["icms_cte_potencial_sem_credito"] == "9999.99"
    assert r["campos_e110_documentados"] == 0
    assert r["ajustes_e111_propostos"] == {}
    assert r["apto_transmitir"] is False
    assert "PENDENCIAS PARA CONCLUIR" in formatar_apuracao_automatica(r)
    assert p == original


def test_ajustes_com_ausencia_revisada_propoem_zero_sem_outros_registros():
    p = _previsao()
    p["confirmacoes_bloco_e"]["revisao_ajustes_e111_confirmada"] = True
    r = preparar_apuracao_automatica(p)
    assert r["ajustes_e111_revisados"] is True
    assert r["ajustes_e111_propostos"]["VL_TOT_AJ_DEBITOS"] == "0.00"
    assert r["ajustes_e111_propostos"]["VL_TOT_AJ_CREDITOS"] == "0.00"
    assert r["qtd_ajustes_e111"] == 0


def test_painel_aponta_ajuste_fiscal_revisado_sem_aplicar():
    p = _previsao()
    p["confirmacoes_bloco_e"]["revisao_ajustes_e111_confirmada"] = True
    p["confirmacoes_bloco_e"]["ajustes_e111"] = [{
        "COD_AJ_APUR": "SP020001", "VL_AJ_APUR": "5.00",
        "DESCR_COMPL_AJ": "Ajuste conferido",
        "documentacao_validada": True,
    }]
    r = preparar_apuracao_automatica(p)
    assert r["ajustes_e111_propostos"]["VL_TOT_AJ_CREDITOS"] == "5.00"
    assert r["qtd_ajustes_e111"] == 1
    assert r["campos_e110_documentados"] == 0


def test_registrar_debito_sem_valor_presumido_e_sem_mutar_previa():
    p = _previsao()
    antes = deepcopy(p)
    confirmacoes = ConfirmacoesICMSXML(CNPJ, "11/2026")
    nova, resumo = registrar_propostas_apuracao(
        p, confirmacoes, registrar_debito=True, referencia_debito=REF_DEBITO,
        conferencia_debito_confirmada=True,
    )
    assert nova.campos_e110_documentados["VL_TOT_DEBITOS"]["valor"] == "15.60"
    assert "VL_TOT_CREDITOS" not in nova.campos_e110_documentados
    assert resumo["registrou_debito"] is True
    assert resumo["apto_transmitir"] is False
    assert confirmacoes.campos_e110_documentados == {}
    assert p == antes


def test_registrar_ajustes_em_lote_nao_presume_credito_do_cte():
    p = _previsao()
    p["confirmacoes_bloco_e"]["revisao_ajustes_e111_confirmada"] = True
    nova, resumo = registrar_propostas_apuracao(
        p, ConfirmacoesICMSXML(CNPJ, "11/2026"),
        registrar_ajustes=True, referencia_ajustes=REF_AJUSTES,
        conferencia_ajustes_confirmada=True,
    )
    assert nova.campos_e110_documentados["VL_TOT_AJ_CREDITOS"]["valor"] == "0.00"
    assert "VL_TOT_CREDITOS" not in nova.campos_e110_documentados
    assert "VL_SLD_CREDOR_ANT" not in nova.campos_e110_documentados
    assert resumo["registrou_ajustes"] is True
    assert resumo["creditos_cte_apropriados_automaticamente"] is False


def test_sem_revisao_de_e111_nao_preenche_zeros():
    p = _previsao()
    with pytest.raises(ValueError, match="nao revisados"):
        registrar_propostas_apuracao(
            p, ConfirmacoesICMSXML(CNPJ, "11/2026"),
            registrar_ajustes=True, referencia_ajustes=REF_AJUSTES,
            conferencia_ajustes_confirmada=True,
        )


def test_sem_conciliacao_de_saida_nao_registra_debito():
    p = _previsao()
    p["documentos"][1]["c190"][0]["VL_ICMS"] = "14.00"
    r = preparar_apuracao_automatica(p)
    assert r["debito_documental_c100_c190"] is None
    with pytest.raises(ValueError, match="nao conciliado"):
        registrar_propostas_apuracao(
            p, ConfirmacoesICMSXML(CNPJ, "11/2026"),
            registrar_debito=True, referencia_debito=REF_DEBITO,
            conferencia_debito_confirmada=True,
        )


def test_nao_registra_proposta_de_outro_cnpj_competencia():
    p = _previsao()
    with pytest.raises(ValueError, match="outro CNPJ"):
        registrar_propostas_apuracao(
            p, ConfirmacoesICMSXML(CNPJ, "12/2026"),
            registrar_debito=True, referencia_debito=REF_DEBITO,
            conferencia_debito_confirmada=True,
        )


def test_lote_conjunto_preserva_referencias_distintas():
    p = _previsao()
    p["confirmacoes_bloco_e"]["revisao_ajustes_e111_confirmada"] = True
    nova, _ = registrar_propostas_apuracao(
        p, ConfirmacoesICMSXML(CNPJ, "11/2026"),
        registrar_debito=True, registrar_ajustes=True,
        referencia_debito=REF_DEBITO, referencia_ajustes=REF_AJUSTES,
        conferencia_debito_confirmada=True,
        conferencia_ajustes_confirmada=True,
    )
    assert nova.campos_e110_documentados["VL_TOT_DEBITOS"]["referencia"] == REF_DEBITO
    assert nova.campos_e110_documentados["VL_TOT_AJ_CREDITOS"]["referencia"] == REF_AJUSTES
