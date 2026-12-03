"""Memoria E110 assistida: nunca substitui escrituracao nem PVA."""
import pytest

from src.sped.gerador_xml_apuracao import (
    CAMPOS_E110, conferir_apuracao_icms,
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
