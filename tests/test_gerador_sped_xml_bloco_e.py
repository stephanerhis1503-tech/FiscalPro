"""Bloco E apenas experimental: nunca gerar apuracao completa sem evidencias."""
import pytest

from src.sped.gerador_xml_bloco_e import (
    CAMPOS_E110_SAIDA,
    montar_memoria_e110_rascunho, formatar_checklist_e110_para_tela,
)
from src.sped.gerador_xml_txt_rascunho import montar_rascunho_txt
from tests.test_gerador_sped_xml_txt_rascunho import previa

CNPJ = "68119724000273"
PERIODO = "11/2026"


def test_e110_com_saldo_zero_confirmado_nao_zera_debitos_creditos():
    resultado = montar_memoria_e110_rascunho(
        confirmacoes={
            "cnpj_empresa": CNPJ,
            "competencia": PERIODO,
            "origem": "DECLARADO_PELO_USUARIO",
            "saldo_credor_anterior_informado": "0.00",
            "creditos_transferencia_por_chave": {"3"*44: "0.00"},
        },
        memoria_documental={
            "cnpj": CNPJ, "competencia": PERIODO,
            "total_icms_c190_saidas_xml": "188.50",
            "credito_potencial_cte_condicionado": "26.86",
        },
        cnpj=CNPJ, competencia=PERIODO,
    )
    assert resultado["registro_e110_candidato"]["VL_SLD_CREDOR_ANT"] == "0.00"
    assert resultado["registro_e110_candidato"]["VL_TOT_DEBITOS"] == ""
    assert resultado["registro_e110_candidato"]["VL_TOT_CREDITOS"] == ""
    assert resultado["registro_e110_candidato"]["VL_ICMS_RECOLHER"] == ""
    assert resultado["icms_saida_xml_para_conferencia"] == "188.50"
    assert resultado["credito_cte_potencial_nao_apropriado"] == "26.86"
    assert len(resultado["campos_pendentes"]) == len(CAMPOS_E110_SAIDA)-1
    assert not resultado["apto_pva"]


def test_e110_rejeita_confirmacoes_de_outra_empresa():
    with pytest.raises(ValueError, match="outro estabelecimento"):
        montar_memoria_e110_rascunho(
            confirmacoes={"cnpj_empresa": "9"*14, "competencia": PERIODO},
            memoria_documental={}, cnpj=CNPJ, competencia=PERIODO,
        )


def test_e110_nao_assume_saldo_zero_sem_confirmacao():
    x = montar_memoria_e110_rascunho(
        confirmacoes={}, memoria_documental={}, cnpj=CNPJ, competencia=PERIODO,
    )
    assert all(valor == "" for valor in x["registro_e110_candidato"].values())
    assert len(x["campos_pendentes"]) == len(CAMPOS_E110_SAIDA)


def test_txt_contem_e001_e100_e110_incompleto_e990_sem_9999():
    p = previa()
    p["confirmacoes_apuracao"] = {
        "cnpj_empresa": CNPJ,
        "competencia": PERIODO,
        "origem": "DECLARADO_PELO_USUARIO",
        "saldo_credor_anterior_informado": "0.00",
    }
    p["memoria_pre_apuracao_e110"] = {
        "cnpj": CNPJ, "competencia": PERIODO,
        "total_icms_c190_saidas_xml": "188.50",
        "credito_potencial_cte_condicionado": "26.86",
    }
    txt = montar_rascunho_txt(p)
    assert "|E001|0|" in txt
    assert "|E100|01112026|30112026|" in txt
    linha = next(x for x in txt.splitlines() if x.startswith("|E110|"))
    partes = linha[1:-1].split("|")  # Preservar campos E110 vazios no final do registro
    assert len(partes) == 15
    assert partes[9] == "0,00"
    assert all(v == "" for ix, v in enumerate(partes) if ix not in (0, 9))
    assert "|E990|4|" in txt
    assert "|9999|" not in txt
    assert "# E110: 1 campo(s) declarado(s); 13 pendente(s)" in txt


def test_checklist_e110_preserva_pendencias_e_zero_declarado():
    resultado = montar_memoria_e110_rascunho(
        confirmacoes={
            "cnpj_empresa": CNPJ, "competencia": PERIODO,
            "origem": "DECLARADO_PELO_USUARIO",
            "saldo_credor_anterior_informado": "0.00",
        },
        memoria_documental={}, cnpj=CNPJ, competencia=PERIODO,
    )
    itens = resultado["checklist_conferencia_e110"]
    assert len(itens) == 14
    assert [item["campo"] for item in itens] == list(CAMPOS_E110_SAIDA)
    por_campo = {item["campo"]: item for item in itens}
    assert por_campo["VL_SLD_CREDOR_ANT"]["situacao"] == "CONFIRMADO"
    assert por_campo["VL_TOT_DEBITOS"]["situacao"] == "PENDENTE"
    assert "CT-e" in por_campo["VL_TOT_CREDITOS"]["conferencia"]
    assert all(item["conferencia"] for item in itens)
    assert resultado["apto_pva"] is False


def test_formatador_checklist_para_aba_sem_apropriar_creditos():
    memoria = montar_memoria_e110_rascunho(
        confirmacoes={"cnpj_empresa": CNPJ, "competencia": PERIODO,
                      "origem": "DECLARADO_PELO_USUARIO",
                      "saldo_credor_anterior_informado": "0.00"},
        memoria_documental={"cnpj": CNPJ, "competencia": PERIODO,
                            "total_icms_c190_saidas_xml": "188.50",
                            "credito_potencial_cte_condicionado": "26.86"},
        cnpj=CNPJ, competencia=PERIODO,
    )
    tela = formatar_checklist_e110_para_tela(memoria)
    assert "Campos declarados: 1 de 14" in tela
    assert "VL_SLD_CREDOR_ANT - DECLARADO_SEM_COMPROVACAO | R$ 0,00" in tela
    assert "VL_TOT_CREDITOS - PENDENTE | NAO INFORMADO" in tela
    assert "R$ 188,50" in tela
    assert "R$ 26,86" in tela
    assert "SPED TXT DEFINITIVO BLOQUEADO" in tela


def test_e110_documentado_aparece_com_referencia_e_nao_apropria_cte():
    dados = {
        "cnpj_empresa": CNPJ, "competencia": PERIODO,
        "origem": "DECLARADO_PELO_USUARIO",
        "saldo_credor_anterior_informado": "0.00",
        "campos_e110_documentados": {
            "VL_TOT_DEBITOS": {
                "valor": "188.50", "referencia": "Relatorio fiscal 11/2026",
            },
        },
    }
    memoria = montar_memoria_e110_rascunho(
        confirmacoes=dados, memoria_documental={
            "cnpj": CNPJ, "competencia": PERIODO,
            "credito_potencial_cte_condicionado": "26.86",
        }, cnpj=CNPJ, competencia=PERIODO,
    )
    assert memoria["registro_e110_candidato"]["VL_TOT_DEBITOS"] == "188.50"
    assert memoria["registro_e110_candidato"]["VL_TOT_CREDITOS"] == ""
    assert memoria["campos_documentados"] == ["VL_TOT_DEBITOS"]
    assert "DOCUMENTADO_A_CONFERIR" in formatar_checklist_e110_para_tela(memoria)
    assert not memoria["apto_pva"]
