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
    assert "VL_TOT_DED" not in r["ajustes_e111_propostos"]
    assert "DEB_ESP" not in r["ajustes_e111_propostos"]
    assert r["subtotais_e111_nao_exclusivos"] == {
        "VL_TOT_DED": "0.00", "DEB_ESP": "0.00",
    }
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
    assert "VL_TOT_DED" not in nova.campos_e110_documentados
    assert "DEB_ESP" not in nova.campos_e110_documentados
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


def test_painel_entradas_reconciliadas_xml_zero_nao_viram_credito(monkeypatch):
    from decimal import Decimal
    import src.sped.gerador_xml_auditoria_entradas as auditoria

    p = _previsao()
    entrada = p["documentos"][0]
    entrada["chave"] = "3" * 44
    entrada["origem"] = "fonte-comprovada.xml"
    entrada["c100"].update({
        "CHV_NFE": "3" * 44, "COD_SIT": "00",
        "VL_ICMS": "0.00",
    })
    entrada["c170"][0]["VL_ICMS"] = "0.00"
    entrada["c170"][0]["CST_ICMS"] = "041"
    entrada["c190"][0].update({
        "VL_OPR": "37049.16",
        "CST_ICMS": "041",
        "VL_ICMS": "0.00",
    })
    monkeypatch.setattr(auditoria, "_valor_xml", lambda _: Decimal("0.00"))
    r = preparar_apuracao_automatica(p)
    assert r["situacao_entradas"] == "XML_CONFERIDO_SEM_ICMS_DESTACADO"
    assert r["auditoria_entradas"]["xml_conferidos"] == 1
    assert r["auditoria_entradas"]["inconsistencias"] == 0
    assert r["auditoria_entradas"]["por_cfop"]["2152"]["icms_c190"] == "0.00"
    assert r["auditoria_entradas"]["credito_apropriado"] is None
    assert r["campos_e110_documentados"] == 0
    texto = formatar_apuracao_automatica(r)
    assert "XML_CONFERIDO_SEM_ICMS_DESTACADO" in texto
    assert "nao declarar VL_TOT_CREDITOS=0" in texto


def test_painel_sem_xml_rechecado_nao_afirma_entradas_concluidas():
    p = _previsao()
    r = preparar_apuracao_automatica(p)
    assert r["situacao_entradas"] != "XML_CONFERIDO_SEM_ICMS_DESTACADO"
    assert r["auditoria_entradas"]["xml_conferidos"] == 0
    assert r["auditoria_entradas"]["credito_apropriado"] is None


def test_registrar_debito_com_correcoes_cde_aplicadas_uma_so_vez():
    from src.sped.gerador_xml_correcoes_cde import criar_correcao_cde

    p = _previsao()
    saida = p["documentos"][1]
    saida["c100"]["VL_ICMS"] = "16.00"
    saida["c190"][0]["VL_ICMS"] = "REVISAR_VALOR"
    p["correcoes_cde_documentadas"] = {
        "cnpj_empresa": p["cnpj"], "competencia": p["competencia"],
        "origem": "DECLARADO_PELO_USUARIO",
        "itens": [
            criar_correcao_cde(
                p, registro="C190", chave=saida["chave"], indice=0,
                campo="VL_ICMS", valor="16.00",
                referencia="NF-e fiscal e documento de suporte 12/2026",
                justificativa="ICMS conciliado com C100 e documento de saida",
            ),
        ],
    }
    original = deepcopy(p)
    painel = preparar_apuracao_automatica(p)
    assert painel["debito_documental_c100_c190"] == "16.00"
    assert painel["correcoes_cde_aplicadas"] == 1
    nova, resultado = registrar_propostas_apuracao(
        p, ConfirmacoesICMSXML(CNPJ, "11/2026"),
        registrar_debito=True, referencia_debito=REF_DEBITO,
        conferencia_debito_confirmada=True,
    )
    assert nova.campos_e110_documentados["VL_TOT_DEBITOS"]["valor"] == "16.00"
    assert resultado["registrou_debito"] is True
    assert p == original


def test_registrar_debito_preserva_ajuste_e111_ja_documentado():
    p = _previsao()
    confirmacoes = ConfirmacoesICMSXML(CNPJ, "11/2026")
    confirmacoes.informar_campo_e110_documentado(
        "VL_TOT_AJ_DEBITOS", "0.00", REF_AJUSTES,
    )
    original = deepcopy(confirmacoes)
    nova, resultado = registrar_propostas_apuracao(
        p, confirmacoes,
        registrar_debito=True, referencia_debito=REF_DEBITO,
        conferencia_debito_confirmada=True,
    )
    assert nova.campos_e110_documentados["VL_TOT_DEBITOS"]["valor"] == "15.60"
    assert nova.campos_e110_documentados["VL_TOT_AJ_DEBITOS"] == original.campos_e110_documentados["VL_TOT_AJ_DEBITOS"]
    assert resultado["registrou_debito"] is True
    assert confirmacoes == original


def test_registrar_ajustes_preserva_campos_anteriores_com_referencias():
    p = _previsao()
    p["confirmacoes_bloco_e"]["revisao_ajustes_e111_confirmada"] = True
    confirmacoes = ConfirmacoesICMSXML(CNPJ, "11/2026")
    confirmacoes.informar_campo_e110_documentado(
        "VL_TOT_AJ_DEBITOS", "0.00", REF_AJUSTES,
    )
    confirmacoes.informar_campo_e110_documentado(
        "VL_SLD_CREDOR_ANT", "0.00", "Saldo anterior revisado para 11/2026",
    )
    original = deepcopy(confirmacoes)
    nova, resultado = registrar_propostas_apuracao(
        p, confirmacoes,
        registrar_ajustes=True, referencia_ajustes=REF_AJUSTES,
        conferencia_ajustes_confirmada=True,
    )
    assert resultado["registrou_ajustes"] is True
    assert nova.campos_e110_documentados["VL_TOT_AJ_DEBITOS"] == original.campos_e110_documentados["VL_TOT_AJ_DEBITOS"]
    assert nova.campos_e110_documentados["VL_SLD_CREDOR_ANT"] == original.campos_e110_documentados["VL_SLD_CREDOR_ANT"]
    assert "VL_TOT_AJ_CREDITOS" in nova.campos_e110_documentados
    assert confirmacoes == original


def test_registrar_debito_e_ajustes_com_referencias_distintas_e_historico():
    p = _previsao()
    p["confirmacoes_bloco_e"]["revisao_ajustes_e111_confirmada"] = True
    confirmacoes = ConfirmacoesICMSXML(CNPJ, "11/2026")
    confirmacoes.informar_campo_e110_documentado(
        "VL_ESTORNOS_DEB", "0.00", "Revisao anterior de estornos 11/2026",
    )
    original = deepcopy(confirmacoes)
    nova, _ = registrar_propostas_apuracao(
        p, confirmacoes,
        registrar_debito=True, registrar_ajustes=True,
        referencia_debito=REF_DEBITO, referencia_ajustes=REF_AJUSTES,
        conferencia_debito_confirmada=True, conferencia_ajustes_confirmada=True,
    )
    assert nova.campos_e110_documentados["VL_ESTORNOS_DEB"] == original.campos_e110_documentados["VL_ESTORNOS_DEB"]
    assert nova.campos_e110_documentados["VL_TOT_DEBITOS"]["referencia"] == REF_DEBITO
    assert nova.campos_e110_documentados["VL_TOT_AJ_CREDITOS"]["referencia"] == REF_AJUSTES
    assert confirmacoes == original
