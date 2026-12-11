"""Testes da revisao E110 local em lote, sem TXT ou creditos automaticos."""
from copy import deepcopy

import pytest

from src.sped.gerador_xml_apuracao import ConfirmacoesICMSXML, CAMPOS_E110
from src.sped.gerador_xml_e110_lote_local import preparar_e110_lote_sem_pva

CNPJ = "68119724000273"
COMP = "12/2026"
REFS = {
    "apuracao": "Conferencia de notas, ajustes e livro fiscal de dezembro",
    "creditos": "Conferencia de notas de entradas e CT-e tomados de dezembro",
    "saldo_anterior": "EFD de novembro e razao contabil de ICMS conferidos",
}


def _memoria():
    return {
        "cnpj": CNPJ, "competencia": COMP, "uf": "SP",
        "memoria_pre_apuracao_e110": {
            "cnpj": CNPJ, "competencia": COMP,
            "total_icms_c190_saidas_xml": "189.00",
            "credito_potencial_cte_condicionado": "1234.56",
        },
    }


def test_lote_sem_pva_aceita_parcial_sem_presumir_zeros_ou_creditos():
    base = ConfirmacoesICMSXML(CNPJ, COMP)
    anterior = deepcopy(base)
    proposta, info = preparar_e110_lote_sem_pva(
        base, previa_corrigida=_memoria(),
        valores={"VL_TOT_DEBITOS": "189,00"},
        referencias=REFS,
        conferencia_documental_confirmada=True,
    )
    assert base == anterior
    assert proposta.campos_e110_documentados["VL_TOT_DEBITOS"]["valor"] == "189.00"
    assert "VL_TOT_CREDITOS" not in proposta.campos_e110_documentados
    assert info["campos_novos"] == 1
    assert len(info["campos_pendentes"]) == 10
    assert info["credito_cte_apropriado_automaticamente"] is False
    assert info["apto_transmitir"] is False


def test_lote_aceita_zero_explicito_com_referencia():
    base = ConfirmacoesICMSXML(CNPJ, COMP)
    proposta, _ = preparar_e110_lote_sem_pva(
        base, previa_corrigida=_memoria(),
        valores={"VL_AJ_DEBITOS": "0,00"},
        referencias=REFS, conferencia_documental_confirmada=True,
    )
    assert proposta.campos_e110_documentados["VL_AJ_DEBITOS"]["valor"] == "0.00"


def test_lote_rejeita_zero_sem_referencia():
    base = ConfirmacoesICMSXML(CNPJ, COMP)
    with pytest.raises(ValueError, match="referencia documental"):
        preparar_e110_lote_sem_pva(
            base, previa_corrigida=_memoria(),
            valores={"VL_AJ_DEBITOS": "0"},
            referencias={}, conferencia_documental_confirmada=True,
        )
    assert not base.campos_e110_documentados


def test_lote_rejeita_valor_ja_conferido_divergente():
    base = ConfirmacoesICMSXML(CNPJ, COMP)
    base.informar_campo_e110_documentado("VL_TOT_DEBITOS", "189.00", REFS["apuracao"])
    with pytest.raises(ValueError, match="comprovacao antiga"):
        preparar_e110_lote_sem_pva(
            base, previa_corrigida=_memoria(),
            valores={"VL_TOT_DEBITOS": "999.00"},
            referencias=REFS, conferencia_documental_confirmada=True,
        )
    assert base.campos_e110_documentados["VL_TOT_DEBITOS"]["valor"] == "189.00"


def test_lote_rejeita_outra_competencia():
    with pytest.raises(ValueError, match="outro CNPJ ou competencia"):
        preparar_e110_lote_sem_pva(
            ConfirmacoesICMSXML(CNPJ, COMP),
            previa_corrigida={"cnpj": CNPJ, "competencia": "11/2026"},
            valores={"VL_TOT_DEBITOS": "189.00"},
            referencias=REFS, conferencia_documental_confirmada=True,
        )


def test_lote_rejeita_grupos_nao_confirmados_e_nao_auto_credita_cte():
    p = _memoria()
    p["memoria_pre_apuracao_e110"]["credito_potencial_cte_condicionado"] = "9999.99"
    proposta, info = preparar_e110_lote_sem_pva(
        ConfirmacoesICMSXML(CNPJ, COMP),
        previa_corrigida=p,
        valores={"VL_TOT_CREDITOS": "0.00"},
        referencias=REFS, conferencia_documental_confirmada=True,
    )
    assert proposta.campos_e110_documentados["VL_TOT_CREDITOS"]["valor"] == "0.00"
    assert info["credito_cte_apropriado_automaticamente"] is False


def test_lote_preenche_11_sem_calcular_final_sem_conciliacoes():
    proposta, info = preparar_e110_lote_sem_pva(
        ConfirmacoesICMSXML(CNPJ, COMP),
        previa_corrigida=_memoria(),
        valores={campo: "0.00" for campo in CAMPOS_E110},
        referencias=REFS, conferencia_documental_confirmada=True,
    )
    assert info["campos_documentados"] == 11
    assert info["campos_pendentes"] == []
    assert info["situacao_calculo"] == "SIMULACAO_PENDENTE"
    assert not info["saldos_derivados"]


def test_lote_conciliacoes_exigem_referencia_documental():
    with pytest.raises(ValueError, match="Referencia de conciliacao"):
        preparar_e110_lote_sem_pva(
            ConfirmacoesICMSXML(CNPJ, COMP),
            previa_corrigida=_memoria(), valores={},
            referencias={},
            conferencia_documental_confirmada=True,
            transferencia_saldo_conferidos=True,
        )


def test_proposta_debito_xml_calcula_sem_gerar_credito():
    from src.sped.gerador_xml_e110_lote_local import calcular_proposta_debitos_xml
    memoria = {
        "cnpj": CNPJ, "competencia": COMP,
        "quantidade_nfes_saida_encontradas": 139,
        "quantidade_nfes_saida_conferidas": 139,
        "conciliacao_c100_c190_sem_divergencias": True,
        "icms_proprio_debito_candidato_lote": "1319.40",
        "total_icms_c190_saidas_xml": "1319.40",
        "total_icms_c100_saidas_xml": "1319.40",
    }
    res = calcular_proposta_debitos_xml(memoria, cnpj=CNPJ, competencia=COMP)
    assert res["valor_documental"] == "1319.40"
    assert res["status"] == "PROPOSTA_NAO_CONFIRMADA"
    assert res["credito_cte_apropriado"] is False


def test_proposta_debito_xml_nao_sugere_valor_com_divergencia():
    from src.sped.gerador_xml_e110_lote_local import calcular_proposta_debitos_xml
    memoria = {
        "cnpj": CNPJ, "competencia": COMP,
        "quantidade_nfes_saida_encontradas": 139,
        "quantidade_nfes_saida_conferidas": 139,
        "conciliacao_c100_c190_sem_divergencias": True,
        "icms_proprio_debito_candidato_lote": "1319.40",
        "total_icms_c190_saidas_xml": "1319.40",
        "total_icms_c100_saidas_xml": "1319.39",
    }
    with pytest.raises(ValueError, match="divergentes"):
        calcular_proposta_debitos_xml(memoria, cnpj=CNPJ, competencia=COMP)
