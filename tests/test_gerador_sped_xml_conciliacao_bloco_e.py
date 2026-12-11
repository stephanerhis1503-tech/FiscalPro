"""Regressoes da conciliacao Bloco E sem envio ao PVA."""
from src.sped.gerador_xml_apuracao import CAMPOS_E110
from src.sped.gerador_xml_conciliacao_bloco_e import (
    diagnosticar_conciliacao_bloco_e, formatar_conciliacao_bloco_e,
)

CNPJ = "68119724000273"
COMPETENCIA = "11/2026"


def conferir(campos=None, documentos=None, declaracoes=None, **kwargs):
    return diagnosticar_conciliacao_bloco_e(
        cnpj=CNPJ, competencia=COMPETENCIA,
        campos_e110=campos, campos_documentados=documentos,
        declaracoes_e111_e116=declaracoes, **kwargs,
    )


def test_sem_comprovacao_preserva_campos_pendentes_e_ausencia_e111():
    resultado = conferir()
    assert resultado["qtd_pendencias"] >= 13
    assert resultado["e110"]["icms_a_recolher"] is None
    assert resultado["e111_e116"]["registros_e111_candidatos"] == []
    assert resultado["apto_pva"] is False
    assert "NAO APURADO" in formatar_conciliacao_bloco_e(resultado)


def test_somente_saldo_anterior_nao_converte_icms_xml_em_debito_final():
    resultado = conferir({"VL_SLD_CREDOR_ANT": "0.00"}, {"VL_SLD_CREDOR_ANT"})
    assert "VL_TOT_DEBITOS" in resultado["e110"]["campos_pendentes"]
    assert resultado["e110"]["icms_a_recolher"] is None


def test_memoria_conferida_ainda_nao_autoriza_efd():
    campos = {chave: "0.00" for chave in CAMPOS_E110}
    campos["VL_TOT_DEBITOS"] = "200.00"
    resultado = conferir(
        campos, set(CAMPOS_E110),
        {"cnpj_empresa": CNPJ, "competencia": COMPETENCIA,
         "origem": "DECLARADO_PELO_USUARIO",
         "revisao_ajustes_e111_confirmada": True,
         "revisao_obrigacoes_e116_confirmada": True,
         "ajustes_e111": [], "obrigacoes_e116": []},
        transferencia_credito_revisada=True, documentos_conciliados=True,
    )
    assert resultado["e110"]["icms_a_recolher"] == "200.00"
    assert resultado["apto_pva"] is False
    assert resultado["qtd_pendencias"] >= 1  # E116 diverge da obrigacao documentada.


def test_nao_transfere_credito_condicionado_cte_para_e110():
    resultado = conferir({"VL_TOT_DEBITOS": "188.50"}, {"VL_TOT_DEBITOS"})
    assert "VL_TOT_CREDITOS" not in resultado["e110"]["campos_confirmados"]
    assert resultado["e110"]["icms_a_recolher"] is None
