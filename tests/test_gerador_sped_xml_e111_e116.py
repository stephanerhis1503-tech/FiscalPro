"""Testes sinteticos de memoria fiscal E111/E116 sem liberar transmissao."""
import pytest

from src.sped.gerador_xml_e111_e116 import preparar_e111_e116

EMPRESA = "68119724000273"
MES = "11/2026"


def executar(confirmacoes=None, e110=None):
    return preparar_e111_e116(
        confirmacoes=confirmacoes,
        registro_e110=e110,
        cnpj=EMPRESA,
        competencia=MES,
    )


def test_sem_declaracao_nao_cria_ajustes_ou_recolhimentos():
    resultado = executar()
    assert resultado["registros_e111_candidatos"] == []
    assert resultado["registros_e116_candidatos"] == []
    assert {p["codigo"] for p in resultado["pendencias"]} >= {
        "E111_REVISAO_PENDENTE", "E116_REVISAO_PENDENTE",
    }
    assert resultado["apto_pva"] is False


def test_ausencia_expressamente_revisada_nao_inventa_registros():
    resultado = executar({
        "cnpj_empresa": EMPRESA, "competencia": MES,
        "origem": "DECLARADO_PELO_USUARIO",
        "revisao_ajustes_e111_confirmada": True,
        "revisao_obrigacoes_e116_confirmada": True,
        "ajustes_e111": [], "obrigacoes_e116": [],
    })
    assert resultado["registros_e111_candidatos"] == []
    assert resultado["registros_e116_candidatos"] == []
    assert resultado["apto_pva"] is False


def test_ajuste_documentado_gera_candidato_mas_exige_tabela_uf():
    resultado = executar({
        "cnpj_empresa": EMPRESA, "competencia": MES,
        "origem": "DECLARADO_PELO_USUARIO",
        "revisao_ajustes_e111_confirmada": True,
        "ajustes_e111": [{
            "COD_AJ_APUR": "SP020001", "DESCR_COMPL_AJ": "Teste",
            "VL_AJ_APUR": "10.00", "documentacao_validada": True,
        }],
    }, {"VL_TOT_AJ_CREDITOS": "10.00"})
    assert resultado["registros_e111_candidatos"][0]["VL_AJ_APUR"] == "10.00"
    assert "E111_TABELA_UF" in {x["codigo"] for x in resultado["pendencias"]}
    assert "E111_E110_DIVERGENTE" not in {x["codigo"] for x in resultado["pendencias"]}


def test_ajustes_diferentes_de_e110_sao_pendencia():
    resultado = executar({
        "cnpj_empresa": EMPRESA, "competencia": MES,
        "origem": "DECLARADO_PELO_USUARIO",
        "revisao_ajustes_e111_confirmada": True,
        "ajustes_e111": [{
            "COD_AJ_APUR": "SP020001", "VL_AJ_APUR": "12.00",
            "documentacao_validada": True,
        }],
    }, {"VL_TOT_AJ_CREDITOS": "10.00"})
    assert "E111_E110_DIVERGENTE" in {x["codigo"] for x in resultado["pendencias"]}


def test_obrigacao_documentada_gera_apenas_candidato():
    resultado = executar({
        "cnpj_empresa": EMPRESA, "competencia": MES,
        "origem": "DECLARADO_PELO_USUARIO",
        "revisao_obrigacoes_e116_confirmada": True,
        "obrigacoes_e116": [{
            "COD_OR": "000", "VL_OR": "100.00",
            "DT_VCTO": "20122026", "COD_REC": "123-4",
            "MES_REF": "112026", "documentacao_validada": True,
        }],
    }, {"VL_ICMS_RECOLHER": "100.00", "DEB_ESP": "0.00"})
    assert resultado["registros_e116_candidatos"][0]["VL_OR"] == "100.00"
    assert resultado["apto_transmitir"] is False
    assert "E116_CODIGOS_UF" in {x["codigo"] for x in resultado["pendencias"]}


@pytest.mark.parametrize("mudanca", [
    {"VL_OR": "-1.00"}, {"VL_OR": "NaN"}, {"DT_VCTO": "31112026"},
    {"MES_REF": "102026"}, {"COD_OR": ""}, {"COD_REC": ""},
])
def test_e116_rejeita_campos_incorretos(mudanca):
    item = {
        "COD_OR": "000", "VL_OR": "100.00", "DT_VCTO": "20122026",
        "COD_REC": "123-4", "MES_REF": "112026",
        "documentacao_validada": True,
    }
    item.update(mudanca)
    with pytest.raises(ValueError):
        executar({
            "cnpj_empresa": EMPRESA, "competencia": MES,
            "origem": "DECLARADO_PELO_USUARIO",
            "revisao_obrigacoes_e116_confirmada": True,
            "obrigacoes_e116": [item],
        })


def test_nao_aceita_outra_filial_ou_registros_sem_documentacao():
    with pytest.raises(ValueError, match="outro CNPJ"):
        executar({"cnpj_empresa": "99999999000199", "competencia": MES})
    with pytest.raises(ValueError, match="comprovacao"):
        executar({
            "cnpj_empresa": EMPRESA, "competencia": MES,
            "origem": "DECLARADO_PELO_USUARIO",
            "revisao_ajustes_e111_confirmada": True,
            "ajustes_e111": [{
                "COD_AJ_APUR": "SP020001", "VL_AJ_APUR": "10.00",
            }],
        })


def test_rascunho_e111_ainda_nao_revisado_nao_vira_candidato():
    resultado = executar({
        "cnpj_empresa": EMPRESA, "competencia": MES,
        "origem": "DECLARADO_PELO_USUARIO",
        "ajustes_e111": [{
            "COD_AJ_APUR": "SP020001", "VL_AJ_APUR": "10.00",
            "documentacao_validada": True,
        }],
        "revisao_ajustes_e111_confirmada": False,
    })
    assert resultado["registros_e111_candidatos"] == []
    assert len(resultado["rascunhos_e111_nao_revisados"]) == 1
    assert "E111_REVISAO_PENDENTE" in {x["codigo"] for x in resultado["pendencias"]}
    assert resultado["apto_pva"] is False


def test_painel_distingue_rascunhos_de_candidatos():
    from src.sped.gerador_xml_e111_e116 import formatar_painel_e111_e116
    resultado = executar()
    texto = formatar_painel_e111_e116(resultado)
    assert "E111 / E116" in texto
    assert "Revisao de ajustes: PENDENTE" in texto
    assert "NAO TRANSMITIR" in texto


def test_e116_pva_mostra_diferenca_mesmo_sem_revisao_das_obrigacoes():
    r = executar(
        {"cnpj_empresa": EMPRESA, "competencia": MES,
         "origem": "DECLARADO_PELO_USUARIO", "obrigacoes_e116": []},
        {"VL_ICMS_RECOLHER": "188.50", "DEB_ESP": "0.00"},
    )
    assert r["conciliacao_e116"]["total_e110"] == "188.50"
    assert r["conciliacao_e116"]["total_e116"] == "0.00"
    assert r["conciliacao_e116"]["diferenca"] == "188.50"
    assert "E116_E110_DIVERGENTE" in {p["codigo"] for p in r["pendencias"]}
    assert r["registros_e116_candidatos"] == []
    assert not r["apto_pva"]
