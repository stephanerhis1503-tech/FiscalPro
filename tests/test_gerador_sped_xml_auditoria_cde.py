"""Auditoria C/D/E identifica lacunas sem alterar documentos nem preencher zeros."""
from copy import deepcopy

from src.sped.gerador_xml_auditoria_cde import auditar_registros_cde, formatar_auditoria_cde
from tests.test_gerador_sped_xml_txt_rascunho import previa


def _codigos(relatorio):
    return {x["codigo"] for x in relatorio["achados"]}


def test_auditoria_identifica_ausencias_por_chave_sem_apropriar_credito():
    dados = previa()
    original = deepcopy(dados)
    resultado = auditar_registros_cde(dados)
    assert resultado["apto_pva"] is False
    assert resultado["bloqueios"] > 0
    assert "CAMPO_SEM_CONFIRMACAO" in _codigos(resultado)
    assert dados == original
    assert "AUDITORIA C/D/E" in formatar_auditoria_cde(resultado)


def test_c170_de_saida_propria_nao_e_obrigatorio_por_inferencia():
    p = previa()
    r = auditar_registros_cde(p)
    assert not any(x["codigo"] == "ITENS_ENTRADA_CONFERIR" and
                   x["registro"] == "C170" and
                   x["chave"] == p["documentos"][1]["c100"].get("CHV_NFE", "")
                   for x in r["achados"])


def test_c190_identifica_grupo_duplicado_sem_somar_duas_vezes():
    p = previa()
    p["documentos"][1]["c190"].append(dict(p["documentos"][1]["c190"][0]))
    r = auditar_registros_cde(p)
    assert "GRUPO_DUPLICADO" in _codigos(r)
    assert p["documentos"][1]["c190"][0]["VL_ICMS"] == "15.60"


def test_c170_identifica_cod_item_unidade_sem_cadastro_e_item_repetido():
    p = previa()
    base = p["documentos"][0]["c170"][0]
    p["documentos"][0]["c170"].append({**base, "COD_ITEM": "NAO_CADASTRADO", "UNID": "CX"})
    r = auditar_registros_cde(p)
    assert {"COD_ITEM_SEM_0200", "UNID_SEM_0190", "NUM_ITEM_DUPLICADO"} <= _codigos(r)


def test_nao_converte_icms_cte_em_zero():
    p = previa()
    r = auditar_registros_cde(p)
    assert any(x["registro"] == "D190" and x["campo"] == "VL_ICMS"
               and x["codigo"] == "CAMPO_SEM_CONFIRMACAO" for x in r["achados"])
    assert p["transportes_d100"][0]["d190"][0]["VL_ICMS"] == "REVISAR_CREDITO"


def test_e110_em_branco_sinaliza_pendencia_sem_calcular_icms():
    r = auditar_registros_cde(previa())
    assert sum(x["registro"] == "E110" and x["codigo"] == "CAMPO_SEM_CONFIRMACAO"
               for x in r["achados"]) == 14
    assert r["apto_transmitir"] is False


def test_d190_sem_cst_confirmado_deixa_reducao_em_revisao():
    p = previa()
    r = auditar_registros_cde(p)
    revisoes = [x for x in r["achados"] if x["registro"] == "D190" and x["campo"] == "VL_RED_BC"]
    assert len(revisoes) == 1
    assert revisoes[0]["classificacao"] == "REVISAO"
    assert revisoes[0]["codigo"] == "REDUCAO_BC_CONDICIONAL"
    assert p["transportes_d100"][0]["d190"][0].get("VL_RED_BC") in ("", None)
    assert r["apto_pva"] is False


def test_d190_cst_020_exige_reducao_documentada():
    p = previa()
    p["transportes_d100"][0]["d190"][0]["CST_ICMS"] = "020"
    r = auditar_registros_cde(p)
    assert any(x["registro"] == "D190"
               and x["codigo"] == "REDUCAO_BC_PENDENTE"
               and x["classificacao"] == "BLOQUEIO" for x in r["achados"])
    assert r["apto_transmitir"] is False


def test_d190_cst_000_nao_presume_zero_na_reducao():
    p = previa()
    p["transportes_d100"][0]["d190"][0]["CST_ICMS"] = "000"
    r = auditar_registros_cde(p)
    assert not any(x["registro"] == "D190" and x["campo"] == "VL_RED_BC"
                   and x["classificacao"] == "BLOQUEIO" for x in r["achados"])
    assert p["transportes_d100"][0]["d190"][0].get("VL_RED_BC") in ("", None)
    assert r["apto_pva"] is False


def test_cte_pai_pendente_nao_e_considerado_validado_pelo_d190():
    p = previa()
    p["transportes_d100"][0]["d190"][0].update({
        "VL_BC_ICMS": "10.00", "VL_ICMS": "1.20",
    })
    r = auditar_registros_cde(p)
    achados = [x for x in r["achados"] if x["codigo"] == "VALOR_PAI_NAO_CONFERIDO"]
    assert {x["campo"] for x in achados} == {"VL_BC_ICMS", "VL_ICMS"}
    assert all(x["registro"] == "D100/D190" for x in achados)
    assert p["transportes_d100"][0]["d100"]["VL_ICMS"] == "REVISAR_CREDITO"


def test_cte_pai_filhos_divergentes_com_valores_declarados():
    p = previa()
    p["transportes_d100"][0]["d100"].update({
        "VL_BC_ICMS": "20.00", "VL_ICMS": "2.40",
    })
    p["transportes_d100"][0]["d190"][0].update({
        "VL_BC_ICMS": "10.00", "VL_ICMS": "1.20",
    })
    r = auditar_registros_cde(p)
    divergencias = [x for x in r["achados"]
                    if x["codigo"] == "VALOR_PAI_FILHO_DIVERGENTE"]
    assert {x["campo"] for x in divergencias} == {"VL_BC_ICMS", "VL_ICMS"}
    assert not r["apto_pva"]


def test_cte_pai_filhos_iguais_nao_criam_bloqueio_adicional():
    p = previa()
    p["transportes_d100"][0]["d100"].update({
        "VL_BC_ICMS": "10.00", "VL_ICMS": "1.20",
    })
    p["transportes_d100"][0]["d190"][0].update({
        "VL_BC_ICMS": "10.00", "VL_ICMS": "1.20",
    })
    r = auditar_registros_cde(p)
    assert not any(x["codigo"] in (
        "VALOR_PAI_NAO_CONFERIDO", "VALOR_PAI_FILHO_DIVERGENTE",
    ) for x in r["achados"])
    assert r["apto_transmitir"] is False


def test_cte_sem_credito_nao_exige_bc_aliquota_icms_zerados():
    p = previa()
    doc = p["transportes_d100"][0]
    doc["tratamento_credito"] = "SEM_CREDITO"
    doc["d100"]["VL_BC_ICMS"] = ""
    doc["d100"]["VL_ICMS"] = ""
    doc["d190"][0]["ALIQ_ICMS"] = ""
    doc["d190"][0]["VL_BC_ICMS"] = ""
    doc["d190"][0]["VL_ICMS"] = ""
    r = auditar_registros_cde(p)
    assert not any(
        x["registro"] == "D190" and x["campo"] in (
            "ALIQ_ICMS", "VL_BC_ICMS", "VL_ICMS"
        )
        for x in r["achados"]
    )
    assert any(x["registro"] == "D190" and x["campo"] == "CST_ICMS"
               for x in r["achados"])
    assert p["transportes_d100"][0]["d190"][0]["VL_ICMS"] == ""
    assert r["apto_pva"] is False


def test_sem_credito_com_icms_documental_copiado_e_bloqueado():
    p = previa()
    doc = p["transportes_d100"][0]
    doc["tratamento_credito"] = "SEM_CREDITO"
    doc["d100"]["VL_ICMS"] = "3.13"
    doc["d190"][0]["VL_BC_ICMS"] = "26.05"
    doc["d190"][0]["VL_ICMS"] = "3.13"
    doc["d190"][0]["ALIQ_ICMS"] = "12.00"
    r = auditar_registros_cde(p)
    contradicoes = [
        x for x in r["achados"] if x["codigo"] == "SEM_CREDITO_CAMPO_INFORMADO"
    ]
    assert {x["registro"] for x in contradicoes} == {"D100", "D190"}
    assert {x["campo"] for x in contradicoes} >= {"VL_ICMS", "VL_BC_ICMS"}
    assert r["bloqueios"] > 0
