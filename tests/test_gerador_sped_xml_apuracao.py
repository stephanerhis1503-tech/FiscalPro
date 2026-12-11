"""Memoria E110 assistida: nunca substitui escrituracao nem PVA."""
import pytest

from src.sped.gerador_xml_apuracao import (
    CAMPOS_E110, ConfirmacoesICMSXML, conferir_apuracao_icms,
)


def test_apuracao_sem_campos_nao_calcula_imposto_a_pagar():
    resultado = conferir_apuracao_icms({}, set())
    assert resultado.situacao == "INCOMPLETA"
    assert "VL_SLD_CREDOR_ANT" in resultado.campos_pendentes
    assert resultado.icms_a_recolher is None
    assert resultado.saldo_apurado is None
    assert not resultado.apto_gerar_efd


def test_icms_destacado_nao_basta_para_apuracao():
    resultado = conferir_apuracao_icms(
        {"VL_TOT_DEBITOS": "188.50"}, {"VL_TOT_DEBITOS"}
    )
    assert resultado.campos_confirmados == {"VL_TOT_DEBITOS": "188.50"}
    assert resultado.icms_a_recolher is None
    assert "VL_TOT_CREDITOS" in resultado.campos_pendentes


def test_zerar_campos_deve_ser_explicito_e_documentado():
    informados = {chave: "0.00" for chave in CAMPOS_E110}
    informados["VL_TOT_DEBITOS"] = "188.50"
    resultado = conferir_apuracao_icms(informados, set(CAMPOS_E110))
    assert resultado.situacao == "SIMULACAO_PENDENTE"
    assert resultado.total_debitos == "188.50"
    assert resultado.icms_a_recolher is None
    assert not resultado.apto_gerar_efd


def test_memoria_conferida_nao_autoriza_efd():
    dados = {chave: "0.00" for chave in CAMPOS_E110}
    dados.update({
        "VL_TOT_DEBITOS": "300.00",
        "VL_TOT_CREDITOS": "90.00",
        "VL_SLD_CREDOR_ANT": "50.00",
        "VL_TOT_DED": "10.00",
        "DEB_ESP": "5.00",
    })
    resultado = conferir_apuracao_icms(
        dados, set(CAMPOS_E110),
        transferencia_credito_revisada=True,
        documentos_conciliados=True,
    )
    assert resultado.situacao == "MEMORIA_CONFERIDA"
    assert resultado.icms_a_recolher == "150.00"
    assert resultado.saldo_credor_transportar == "0.00"
    assert resultado.debitos_especiais == "5.00"
    assert not resultado.apto_gerar_efd


def test_campos_nao_documentados_bloqueiam_calculo():
    dados = {chave: "0.00" for chave in CAMPOS_E110}
    resultado = conferir_apuracao_icms(
        dados, set(CAMPOS_E110) - {"VL_SLD_CREDOR_ANT"},
        transferencia_credito_revisada=True, documentos_conciliados=True,
    )
    assert resultado.situacao == "INCOMPLETA"
    assert "VL_SLD_CREDOR_ANT" in resultado.campos_pendentes
    assert resultado.icms_a_recolher is None


@pytest.mark.parametrize("valor", ["-1", "NaN", "Infinity", "1.005", "abc"])
def test_valores_invalidos_rejeitados(valor):
    with pytest.raises(ValueError):
        conferir_apuracao_icms(
            {"VL_TOT_DEBITOS": valor}, {"VL_TOT_DEBITOS"}
        )

def test_confirmacoes_rota_sem_saldo_credor_e_sem_credito_transferencia():
    declaracao = ConfirmacoesICMSXML("68.119.724/0002-73", "11/2026")
    declaracao.informar_saldo_credor_anterior("0.00")
    chave = "31261068119724000192550020000003291349324050"
    declaracao.informar_credito_transferencia(chave, "0.00")
    assert declaracao.campos_e110_declarados() == {"VL_SLD_CREDOR_ANT": "0.00"}
    saida = declaracao.como_dict()
    assert saida["creditos_transferencia_por_chave"][chave] == "0.00"
    assert saida["comprovacao_documental"] == "PENDENTE"
    assert saida["apto_gerar_efd"] is False
    resultado = conferir_apuracao_icms(
        declaracao.campos_e110_declarados(), {"VL_SLD_CREDOR_ANT"}
    )
    assert "VL_TOT_CREDITOS" in resultado.campos_pendentes
    assert resultado.icms_a_recolher is None


def test_credito_transferencia_nao_zera_creditos_do_mes():
    declaracao = ConfirmacoesICMSXML("68119724000273", "11/2026")
    declaracao.informar_credito_transferencia(
        "31261068119724000192550020000003291349324050", 0
    )
    assert "VL_TOT_CREDITOS" not in declaracao.campos_e110_declarados()


def test_credito_transferencia_rejeita_chave_invalida():
    declaracao = ConfirmacoesICMSXML("68119724000273", "11/2026")
    with pytest.raises(ValueError):
        declaracao.informar_credito_transferencia("329", 0)


def test_finalidade_nao_interfere_na_remocao_credito_transferencia():
    """Regression: confirmar COD_FIN nao usa uma chave NF-e inexistente."""
    confirmacao = ConfirmacoesICMSXML("68119724000273", "11/2026")
    chave = "3" * 44
    confirmacao.informar_credito_transferencia(chave, "0.00")
    confirmacao.confirmar_finalidade_efd("0")
    assert confirmacao.como_dict()["cod_fin_efd"] == "0"
    assert confirmacao.creditos_transferencia_por_chave[chave] == "0.00"
    confirmacao.remover_credito_transferencia(chave)
    assert confirmacao.creditos_transferencia_por_chave == {}
    assert confirmacao.cod_fin_efd == "0"


def test_e110_deducao_maior_que_saldo_gera_credito_condicionado():
    dados = {chave: "0.00" for chave in CAMPOS_E110}
    dados.update({
        "VL_TOT_DEBITOS": "100.00", "VL_TOT_CREDITOS": "90.00",
        "VL_TOT_DED": "20.00",
    })
    resultado = conferir_apuracao_icms(
        dados, set(CAMPOS_E110),
        transferencia_credito_revisada=True, documentos_conciliados=True,
    )
    assert resultado.saldo_apurado == "10.00"
    assert resultado.saldo_credor_transportar == "10.00"
    assert resultado.icms_a_recolher is None
    assert resultado.situacao == "SIMULACAO_PENDENTE"
    assert any("Deducao superior" in obs for obs in resultado.observacoes)
    assert resultado.apto_gerar_efd is False


def test_e110_credito_maior_que_debito_mantem_saldo_credor():
    dados = {chave: "0.00" for chave in CAMPOS_E110}
    dados.update({"VL_TOT_DEBITOS": "60.00", "VL_TOT_CREDITOS": "100.00"})
    resultado = conferir_apuracao_icms(
        dados, set(CAMPOS_E110),
        transferencia_credito_revisada=True, documentos_conciliados=True,
    )
    assert resultado.saldo_apurado == "0.00"
    assert resultado.saldo_credor_transportar == "40.00"
    assert resultado.icms_a_recolher == "0.00"
    assert resultado.apto_gerar_efd is False


def test_e110_documentado_guarda_referencia_e_nao_autoriza_efd():
    c = ConfirmacoesICMSXML("68119724000273", "11/2026")
    c.informar_campo_e110_documentado("VL_TOT_DEBITOS", "188,50", "Relatorio de apuracao 11/2026")
    assert c.campos_e110_declarados()["VL_TOT_DEBITOS"] == "188.50"
    assert c.campos_e110_com_documentacao() == {"VL_TOT_DEBITOS"}
    assert c.como_dict()["campos_e110_documentados"]["VL_TOT_DEBITOS"]["referencia"]
    assert c.como_dict()["apto_gerar_efd"] is False


def test_e110_comprovacao_alterada_nao_presume_zero_ou_credito():
    c = ConfirmacoesICMSXML("68119724000273", "11/2026")
    c.informar_saldo_credor_anterior("0.00")
    c.informar_campo_e110_documentado("VL_SLD_CREDOR_ANT", "0.00", "EFD anterior confirmada")
    c.informar_saldo_credor_anterior("10.00")
    assert "VL_SLD_CREDOR_ANT" not in c.campos_e110_com_documentacao()
    assert c.campos_e110_declarados()["VL_SLD_CREDOR_ANT"] == "10.00"


def test_e110_rejeita_referencia_ausente_ou_campo_derivado():
    c = ConfirmacoesICMSXML("68119724000273", "11/2026")
    with pytest.raises(ValueError):
        c.informar_campo_e110_documentado("VL_TOT_CREDITOS", "20.00", "curto")
    with pytest.raises(ValueError):
        c.informar_campo_e110_documentado("VL_ICMS_RECOLHER", "20.00", "Apuracao conferida")
    assert c.campos_e110_com_documentacao() == set()
