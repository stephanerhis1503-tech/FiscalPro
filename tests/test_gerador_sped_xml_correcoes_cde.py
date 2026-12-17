"""Regressoes: correcao documental C/D atua somente na copia da previa."""
from copy import deepcopy
import pytest

from src.sped.gerador_xml_correcoes_cde import (
    aplicar_correcoes_cde, criar_correcao_cde, validar_correcoes_cde,
)
from tests.test_gerador_sped_xml_txt_rascunho import previa


def _origem():
    p = previa()
    p["documentos"][0]["chave"] = "3" * 44
    p["documentos"][0]["c100"]["CHV_NFE"] = "3" * 44
    p["transportes_d100"][0]["chave"] = "4" * 44
    p["transportes_d100"][0]["d100"]["CHV_CTE"] = "4" * 44
    return p


def _declaracao(p, registro="D190", campo="VL_ICMS", valor="0.00"):
    chave = "4" * 44 if registro.startswith("D") else "3" * 44
    item = criar_correcao_cde(
        p, registro=registro, chave=chave, indice=0,
        campo=campo, valor=valor,
        referencia="Documento fiscal de suporte 11/2026",
        justificativa="Revisao do tratamento tributario conforme suporte",
    )
    return {"cnpj_empresa": p["cnpj"], "competencia": p["competencia"],
            "origem": "DECLARADO_PELO_USUARIO", "itens": [item]}


def test_aplica_somente_na_copia_e_preserva_xml_original():
    p = _origem()
    original = deepcopy(p)
    d = _declaracao(p)
    copia, r = aplicar_correcoes_cde(p, d)
    assert r["quantidade_aplicadas"] == 1
    assert r["quantidade_bloqueadas"] == 0
    assert copia["transportes_d100"][0]["d190"][0]["VL_ICMS"] == "0.00"
    assert p == original
    assert r["apto_pva"] is False


def test_correcao_obsoleta_e_bloqueada_nao_aplicada():
    p = _origem()
    d = _declaracao(p)
    novo = deepcopy(p)
    novo["transportes_d100"][0]["d190"][0]["CFOP"] = "1353"
    copia, resultado = aplicar_correcoes_cde(novo, d)
    assert resultado["quantidade_aplicadas"] == 0
    assert resultado["quantidade_bloqueadas"] == 1
    assert copia["transportes_d100"][0]["d190"][0]["VL_ICMS"] == "REVISAR_CREDITO"


def test_correcao_duplicada_e_rejeitada():
    p = _origem()
    d = _declaracao(p)
    d["itens"].append(dict(d["itens"][0]))
    with pytest.raises(ValueError, match="duplicado"):
        validar_correcoes_cde(cnpj=p["cnpj"], competencia=p["competencia"], declaracoes=d)


def test_nao_sobrescreve_icms_confirmado_no_xml():
    p = _origem()
    with pytest.raises(ValueError, match="ja possui valor"):
        _declaracao(p, registro="C190", campo="VL_ICMS", valor="0.00")


def test_correcao_fiscal_sem_documento_ou_negativa_rejeitada():
    p = _origem()
    with pytest.raises(ValueError):
        _declaracao(p, registro="D190", campo="VL_ICMS", valor="-1.00")
    d = _declaracao(p)
    d["itens"][0]["documentacao_validada"] = False
    with pytest.raises(ValueError):
        validar_correcoes_cde(cnpj=p["cnpj"], competencia=p["competencia"], declaracoes=d)


def test_campo_d100_documentado_em_vez_de_modificar_cte():
    p = _origem()
    d = _declaracao(p, registro="D100", campo="TP_CTE", valor="0")
    copia, resultado = aplicar_correcoes_cde(p, d)
    assert resultado["quantidade_aplicadas"] == 1
    assert copia["transportes_d100"][0]["d100"]["TP_CTE"] == "0"
    assert "TP_CTE" not in p["transportes_d100"][0]["d100"]


def test_correcao_outro_periodo_nao_reutilizada():
    p = _origem()
    d = _declaracao(p)
    d["competencia"] = "10/2026"
    with pytest.raises(ValueError, match="outro CNPJ"):
        aplicar_correcoes_cde(p, d)


def test_d100_base_e_icms_podem_ser_documentados_sem_editar_xml():
    p = _origem()
    original = deepcopy(p)
    for campo, valor in (("VL_BC_ICMS", "0.00"), ("VL_ICMS", "0.00")):
        d = _declaracao(p, registro="D100", campo=campo, valor=valor)
        copia, rel = aplicar_correcoes_cde(p, d)
        assert rel["quantidade_aplicadas"] == 1
        assert copia["transportes_d100"][0]["d100"][campo] == "0.00"
    assert p == original


def test_cst_d190_confirmado_em_lote_apenas_para_ctes_sem_cst():
    from src.sped.gerador_xml_correcoes_cde import criar_correcoes_cst_d190_lote
    p = _origem()
    itens = criar_correcoes_cst_d190_lote(
        p, cst="000",
        referencia="CST confirmado pelo fiscal 11/2026",
        justificativa="Enquadramento D190 confirmado sob enfoque tomador",
    )
    assert len(itens) == 1
    assert itens[0]["registro"] == "D190"
    assert itens[0]["campo"] == "CST_ICMS"
    assert itens[0]["valor_corrigido"] == "000"
    d = {"cnpj_empresa": p["cnpj"], "competencia": p["competencia"],
         "origem": "DECLARADO_PELO_USUARIO", "itens": itens}
    copia, rel = aplicar_correcoes_cde(p, d)
    assert rel["quantidade_aplicadas"] == 1
    assert copia["transportes_d100"][0]["d190"][0]["CST_ICMS"] == "000"
    assert p["transportes_d100"][0]["d190"][0]["CST_ICMS"] == "REVISAR_ORIGEM"
    assert copia["transportes_d100"][0]["d190"][0]["VL_ICMS"] == "REVISAR_CREDITO"
    assert copia["transportes_d100"][0]["d190"][0].get("VL_BC_ICMS") == p["transportes_d100"][0]["d190"][0].get("VL_BC_ICMS")


def test_cst_d190_lote_nao_sobrescreve_codigo_existente():
    from src.sped.gerador_xml_correcoes_cde import criar_correcoes_cst_d190_lote
    p = _origem()
    p["transportes_d100"][0]["d190"][0]["CST_ICMS"] = "040"
    with pytest.raises(ValueError, match="conflito"):
        criar_correcoes_cst_d190_lote(
            p, cst="000", referencia="Classificacao fiscal conferida",
            justificativa="Classificacao tributaria do tomador",
        )


def test_lote_d190_calcula_bc_integral_aliquota_12_e_reducao_zero():
    from src.sped.gerador_xml_correcoes_cde import criar_correcoes_calculo_d190_lote
    p = _origem()
    t = p["transportes_d100"][0]
    t["tratamento_credito"] = "CREDITO_A_CONFERIR"
    t["d190"][0]["ALIQ_ICMS"] = "12.00"
    itens = criar_correcoes_calculo_d190_lote(
        p, referencia="CT-e fiscal e regra confirmada para 11/2026",
        justificativa="Base integral e ICMS conforme aliquota documental",
    )
    campos = {(i["registro"], i["campo"]): i["valor_corrigido"] for i in itens}
    assert campos == {
        ("D190", "CST_ICMS"): "000",
        ("D190", "VL_BC_ICMS"): "26.05",
        ("D190", "VL_ICMS"): "3.13",
        ("D190", "VL_RED_BC"): "0.00",
        ("D100", "VL_BC_ICMS"): "26.05",
        ("D100", "VL_ICMS"): "3.13",
    }
    d = {"cnpj_empresa": p["cnpj"], "competencia": p["competencia"],
         "origem": "DECLARADO_PELO_USUARIO", "itens": itens}
    copia, rel = aplicar_correcoes_cde(p, d)
    assert rel["quantidade_aplicadas"] == 6
    assert copia["transportes_d100"][0]["d190"][0]["VL_ICMS"] == "3.13"
    assert copia["transportes_d100"][0]["d100"]["VL_ICMS"] == "3.13"
    assert p["transportes_d100"][0]["d190"][0]["VL_ICMS"] == "REVISAR_CREDITO"


def test_lote_d190_calcula_aliquota_7_por_cte_e_bloqueia_divergencia_xml():
    from src.sped.gerador_xml_correcoes_cde import criar_correcoes_calculo_d190_lote
    p = _origem()
    t = p["transportes_d100"][0]
    t["tratamento_credito"] = "CREDITO_A_CONFERIR"
    t["d190"][0].update({
        "ALIQ_ICMS": "7.00", "BASE_ICMS_XML_INFORMADA": True,
        "BASE_ICMS_XML": "26.05", "ICMS_XML_INFORMADO": True,
        "ICMS_DESTACADO_XML": "1.82",
    })
    itens = criar_correcoes_calculo_d190_lote(
        p, referencia="CT-e fiscal e regra confirmada para 11/2026",
        justificativa="Base integral e ICMS conforme aliquota documental",
    )
    assert next(i for i in itens if i["registro"] == "D190" and i["campo"] == "VL_ICMS")["valor_corrigido"] == "1.82"
    t["d190"][0]["ICMS_DESTACADO_XML"] = "2.00"
    with pytest.raises(ValueError, match="difere do XML"):
        criar_correcoes_calculo_d190_lote(
            p, referencia="CT-e fiscal e regra confirmada para 11/2026",
            justificativa="Base integral e ICMS conforme aliquota documental",
        )


def test_lote_d190_ignora_chave_ja_documentada_e_preserva_outros_ctes():
    from src.sped.gerador_xml_correcoes_cde import criar_correcoes_calculo_d190_lote
    from copy import deepcopy

    p = _origem()
    original = deepcopy(p)
    primeiro = p["transportes_d100"][0]["chave"]
    segundo = deepcopy(p["transportes_d100"][0])
    segundo["chave"] = "5" * 44
    segundo["d100"]["CHV_CTE"] = "5" * 44
    segundo["d190"][0]["ALIQ_ICMS"] = "12.00"
    segundo["tratamento_credito"] = "CREDITO_A_CONFERIR"
    p["transportes_d100"].append(segundo)

    # CT-e antigo pode possuir situacao distinta: nao deve impedir
    # a conferencia estritamente documental dos documentos novos.
    p["transportes_d100"][0]["tratamento_credito"] = "SEM_CREDITO"
    itens = criar_correcoes_calculo_d190_lote(
        p,
        referencia="Conferencia documental novos CT-e 12/2026",
        justificativa="Base e ICMS documentados para tomador",
        chaves_ja_conferidas={primeiro},
    )
    assert len(itens) == 6
    assert {i["chave"] for i in itens} == {"5" * 44}
    assert {i["registro"] for i in itens} == {"D100", "D190"}
    assert p["transportes_d100"][0] == original["transportes_d100"][0] | {"tratamento_credito": "SEM_CREDITO"}


def test_corrigir_mais_de_mil_campos_documentados_em_um_periodo():
    p = _origem()
    base = _declaracao(p)["itens"][0]
    # 1001 chaves distintas, mesmo campo; valida tamanho de lote,
    # mantendo verificacoes individuais das evidencias.
    itens = [
        {**base, "chave": f"{n:044d}"}
        for n in range(1, 1002)
    ]
    declaracoes = {
        "cnpj_empresa": p["cnpj"],
        "competencia": p["competencia"],
        "origem": "DECLARADO_PELO_USUARIO",
        "itens": itens,
    }
    validadas = validar_correcoes_cde(
        cnpj=p["cnpj"],
        competencia=p["competencia"],
        declaracoes=declaracoes,
    )
    assert len(validadas["itens"]) == 1001


def test_lote_d190_exclui_sem_credito_sem_modificar_outros_documentos():
    from src.sped.gerador_xml_correcoes_cde import criar_correcoes_calculo_d190_lote

    p = _origem()
    original = deepcopy(p)
    sem_credito = p["transportes_d100"][0]
    sem_credito["tratamento_credito"] = "SEM_CREDITO"
    elegivel = deepcopy(sem_credito)
    elegivel["chave"] = "5" * 44
    elegivel["d100"]["CHV_CTE"] = "5" * 44
    elegivel["tratamento_credito"] = "CREDITO_A_CONFERIR"
    elegivel["d190"][0]["ALIQ_ICMS"] = "12.00"
    p["transportes_d100"].append(elegivel)
    itens = criar_correcoes_calculo_d190_lote(
        p,
        referencia="Conferencia fiscal documental 12/2026",
        justificativa="Calculo documental sujeito a aprovacao",
        excluir_sem_credito=True,
    )
    assert len(itens) == 6
    assert {item["chave"] for item in itens} == {"5" * 44}
    assert p["transportes_d100"][0] == {**original["transportes_d100"][0], "tratamento_credito": "SEM_CREDITO"}
    with pytest.raises(ValueError, match="SEM_CREDITO"):
        criar_correcoes_calculo_d190_lote(
            p,
            referencia="Conferencia fiscal documental 12/2026",
            justificativa="Calculo documental sujeito a aprovacao",
        )
