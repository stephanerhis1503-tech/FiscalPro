"""Montagem integrada nao confunde estrutura candidata com EFD fiscal."""
from src.sped.gerador_xml_montagem_integrada import (
    diagnosticar_montagem_integrada, formatar_montagem_integrada,
)
from tests.test_gerador_sped_xml_txt_rascunho import previa


def declaracoes(p):
    p["confirmacoes_aplicabilidade"] = {
        "cnpj_empresa": p["cnpj"],
        "competencia": p["competencia"],
        "uf": p["uf"],
        "origem": "DECLARADO_PELO_USUARIO",
        "blocos": {
            "G": {"situacao": "SEM_CIAP_CONFIRMADO", "revisado": True,
                  "referencia": "Cadastro do ativo revisado 11/2026"},
            "H": {"situacao": "SEM_INVENTARIO_EXIGIVEL", "revisado": True,
                  "referencia": "Obrigacoes de inventario revistas 11/2026"},
            "K": {"situacao": "RCPE_NAO_EXIGIVEL", "revisado": True,
                  "referencia": "Analise do perfil fiscal da empresa"},
            "1": {"situacao": "SEM_REGISTROS_ADICIONAIS", "revisado": True,
                  "referencia": "Apuracao revisada pela contabilidade"},
        },
    }
    return p


def test_sem_revisao_blocos_impede_montagem_final():
    resultado = diagnosticar_montagem_integrada(previa())
    assert resultado["estrutura_montada"] is False
    assert set(resultado["blocos_complementares_nao_montados"]) == {"G", "H", "K", "1"}
    assert resultado["apto_pva"] is False
    assert "INCOMPLETA" in formatar_montagem_integrada(resultado)


def test_revisados_geram_estrutura_mas_nao_apuracao():
    resultado = diagnosticar_montagem_integrada(declaracoes(previa()))
    assert resultado["estrutura_montada"] is True
    assert resultado["linhas_estrutura_candidata"] > sum(resultado["linhas_blocos_fiscais"].values())
    assert any(p["codigo"] == "E110_SEM_DOCUMENTACAO_COMPLETA" for p in resultado["pendencias"])
    assert any(p["codigo"] == "PVA_NAO_EXECUTADO" for p in resultado["pendencias"])
    assert resultado["apto_transmitir"] is False


def test_estrutura_revisada_nao_apropria_cte_pendente():
    p = declaracoes(previa())
    r = diagnosticar_montagem_integrada(p)
    assert r["registros_e111_candidatos_nao_exportados"] == 0
    assert r["registros_e116_candidatos_nao_exportados"] == 0
    assert r["apto_pva"] is False
    assert p["transportes_d100"][0]["d190"][0]["VL_ICMS"] == "REVISAR_CREDITO"


def test_c101_pendente_difal_fcp_e300():
    p = declaracoes(previa())
    p["documentos"][1]["c101_candidato"] = {
        "VL_FCP_UF_DEST": "0.00", "VL_ICMS_UF_DEST": "10.00", "VL_ICMS_UF_REM": "0.00",
    }
    r = diagnosticar_montagem_integrada(p)
    assert any(x["codigo"] == "DIFAL_FCP_E300_PENDENTE" for x in r["pendencias"])
    assert r["apto_pva"] is False


def test_apto_gerar_txt_true_nao_autoriza_montagem():
    p = declaracoes(previa())
    p["apto_gerar_txt"] = True
    import pytest
    with pytest.raises(ValueError):
        diagnosticar_montagem_integrada(p)


def test_e111_revisado_2026_integrado_sem_campo_2027():
    p = declaracoes(previa())
    p["confirmacoes_bloco_e"] = {
        "cnpj_empresa": p["cnpj"], "competencia": p["competencia"],
        "origem": "DECLARADO_PELO_USUARIO",
        "revisao_ajustes_e111_confirmada": True,
        "revisao_obrigacoes_e116_confirmada": True,
        "ajustes_e111": [{
            "COD_AJ_APUR": "SP020001", "VL_AJ_APUR": "10.00",
            "DESCR_COMPL_AJ": "Teste documental", "documentacao_validada": True,
        }],
        "obrigacoes_e116": [],
    }
    resultado = diagnosticar_montagem_integrada(p)
    assert resultado["estrutura_montada"] is True
    assert resultado["registros_e_revisados_na_memoria"] == 1
    assert resultado["linhas_blocos_fiscais"]["E"] == 5
    assert any(x["codigo"] == "DETALHES_E111_E116_CANDIDATOS"
               for x in resultado["pendencias"])
    assert resultado["apto_pva"] is False


def test_e116_revisado_integrado_memoria_sem_recolher_automatico():
    p = declaracoes(previa())
    p["confirmacoes_bloco_e"] = {
        "cnpj_empresa": p["cnpj"], "competencia": p["competencia"],
        "origem": "DECLARADO_PELO_USUARIO",
        "revisao_ajustes_e111_confirmada": True,
        "revisao_obrigacoes_e116_confirmada": True,
        "ajustes_e111": [],
        "obrigacoes_e116": [{
            "COD_OR": "000", "VL_OR": "100.00", "DT_VCTO": "20122026",
            "COD_REC": "123-4", "MES_REF": "112026",
            "documentacao_validada": True,
        }],
    }
    resultado = diagnosticar_montagem_integrada(p)
    assert resultado["estrutura_montada"] is True
    assert resultado["registros_e_revisados_na_memoria"] == 1
    assert resultado["apto_transmitir"] is False


def test_e111_nao_revisado_fica_fora_memoria():
    p = declaracoes(previa())
    p["confirmacoes_bloco_e"] = {
        "cnpj_empresa": p["cnpj"], "competencia": p["competencia"],
        "origem": "DECLARADO_PELO_USUARIO",
        "revisao_ajustes_e111_confirmada": False,
        "ajustes_e111": [{
            "COD_AJ_APUR": "SP020001", "VL_AJ_APUR": "10.00",
            "documentacao_validada": True,
        }],
    }
    resultado = diagnosticar_montagem_integrada(p)
    assert resultado["registros_e_revisados_na_memoria"] == 0
    assert any(x["codigo"] == "DETALHES_E111_E116_EM_REVISAO"
               for x in resultado["pendencias"])


def test_difal_fcp_por_uf_mantem_separacao_do_e110():
    p = declaracoes(previa())
    p["triagem_difal_nfe"] = [{
        "chave": "3" * 44,
        "numero": "127",
        "uf_destino": "BA",
        "id_dest": "2",
        "ind_final": "1",
        "ind_ie_dest": "9",
        "status": "C101_CANDIDATO_NAO_HOMOLOGADO",
        "valores_xml": {
            "vFCPUFDest": "2.00",
            "vICMSUFDest": "10.00",
            "vICMSUFRemet": "0.00",
        },
        "c101_candidato": {
            "VL_FCP_UF_DEST": "2.00",
            "VL_ICMS_UF_DEST": "10.00",
            "VL_ICMS_UF_REM": "0.00",
        },
        "alertas": [],
    }]
    r = diagnosticar_montagem_integrada(p)
    assert r["difal_fcp_por_uf"]["BA"]["difal_documental"] == "10.00"
    assert r["difal_fcp_por_uf"]["BA"]["fcp_documental"] == "2.00"
    assert r["difal_fcp_por_uf"]["BA"]["e300_e310_prontos"] is False
    assert any(x["codigo"] == "DIFAL_FCP_E300_PENDENTE" for x in r["pendencias"])
    assert r["apto_pva"] is False
