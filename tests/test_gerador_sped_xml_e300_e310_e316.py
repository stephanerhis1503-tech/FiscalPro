"""Testes da apuracao documental DIFAL/FCP - nenhum dado presume pagamento."""
import pytest

from src.sped.gerador_xml_e300_e310_e316 import (
    CAMPOS_E310, modelo_conferencia_difal, preparar_e300_e310_e316,
    linhas_e300_e310_e316,
)

CNPJ = "68119724000273"
MES = "11/2026"


def modelo():
    return modelo_conferencia_difal(
        cnpj=CNPJ, competencia=MES, uf_origem="SP", ufs_destino=["BA"],
    )


def preparar(d, triagens=None):
    return preparar_e300_e310_e316(
        cnpj=CNPJ, competencia=MES, uf_origem="SP",
        declaracoes=d, triagens=triagens,
    )


def test_sem_declaracao_bloqueia_uf_destino_do_xml():
    triagem = [{"uf_destino": "BA", "chave": "3" * 44}]
    r = preparar({}, triagem)
    assert "BA" in r["ufs_sem_candidato"]
    assert not r["candidatos_por_uf"]
    assert not r["apto_pva"]


def test_modelo_nao_inventa_zeros():
    d = modelo()
    assert len(CAMPOS_E310) == 20
    assert all(v == "" for v in d["ufs"]["BA"]["e310"].values())
    assert d["ufs"]["BA"]["revisado"] is False


def test_dados_zerados_documentados_geram_candidato_sem_liberar_pva():
    d = modelo()
    item = d["ufs"]["BA"]
    item.update(revisado=True, referencia_documental="Apuracao novembro validada",
                documentos_conciliados=True, codigos_receita_conferidos=True)
    item["e310"] = {"IND_MOV_FCP_DIFAL": "1", **{campo: "0.00" for campo in CAMPOS_E310}}
    r = preparar(d)
    assert "BA" in r["candidatos_por_uf"]
    linhas = linhas_e300_e310_e316(r)
    assert linhas[0] == "|E300|BA|01112026|30112026|"
    assert linhas[1].startswith("|E310|1|0,00|")
    assert len(linhas) == 2
    assert not r["apto_transmitir"]


def test_e316_soma_divergente_impede_candidato():
    d = modelo()
    item = d["ufs"]["BA"]
    item.update(revisado=True, referencia_documental="Apuracao novembro validada",
                documentos_conciliados=True, codigos_receita_conferidos=True)
    campos = {campo: "0.00" for campo in CAMPOS_E310}
    campos.update(VL_TOT_DEBITOS_DIFAL="100.00", VL_SLD_DEV_ANT_DIFAL="100.00",
                  VL_RECOL_DIFAL="100.00")
    item["e310"] = {"IND_MOV_FCP_DIFAL": "1", **campos}
    r = preparar(d)
    assert "BA" in r["ufs_sem_candidato"]
    assert any(x["codigo"] == "E316_E310_DIVERGENTE" for x in r["pendencias"])


def test_e316_comprova_obrigacao_mas_nao_pagamento():
    d = modelo()
    item = d["ufs"]["BA"]
    item.update(revisado=True, referencia_documental="Apuracao novembro validada",
                documentos_conciliados=True, codigos_receita_conferidos=True)
    campos = {campo: "0.00" for campo in CAMPOS_E310}
    campos.update(VL_TOT_DEBITOS_DIFAL="100.00", VL_SLD_DEV_ANT_DIFAL="100.00",
                  VL_RECOL_DIFAL="100.00")
    item["e310"] = {"IND_MOV_FCP_DIFAL": "1", **campos}
    item["e316"] = [{
        "COD_OR": "003", "VL_OR": "100.00", "DT_VCTO": "20122026",
        "COD_REC": "123-4", "MES_REF": "112026",
        "referencia_documental": "Documento fiscal da obrigacao",
        "documentacao_validada": True,
    }]
    r = preparar(d)
    assert len(r["candidatos_por_uf"]["BA"]["e316"]) == 1
    assert len(linhas_e300_e310_e316(r)) == 3
    assert not r["apto_pva"]


def test_campos_em_branco_nao_viram_zero():
    d = modelo()
    item = d["ufs"]["BA"]
    item.update(revisado=True, referencia_documental="Apuracao novembro validada",
                documentos_conciliados=True, codigos_receita_conferidos=True)
    item["e310"] = {"IND_MOV_FCP_DIFAL": "1", "VL_RECOL_DIFAL": "0.00"}
    r = preparar(d)
    assert "BA" in r["ufs_sem_candidato"]
    assert any(x["codigo"] == "E310_CAMPOS_PENDENTES" for x in r["pendencias"])


@pytest.mark.parametrize("campo,valor", [
    ("VL_RECOL_FCP", "-1.00"), ("VL_RECOL_DIFAL", "NaN"),
    ("VL_RECOL_DIFAL", "1.001"),
])
def test_valores_fiscais_invalidos_rejeitados(campo, valor):
    d = modelo()
    d["ufs"]["BA"]["e310"][campo] = valor
    with pytest.raises(ValueError):
        preparar(d)


def test_uf_cnpj_competencia_isolados():
    d = modelo()
    d["competencia"] = "10/2026"
    with pytest.raises(ValueError, match="outro CNPJ"):
        preparar(d)


def test_e316_divergente_informa_uf_e_valores_nao_cria_guia():
    d = modelo()
    item = d["ufs"]["BA"]
    item.update(revisado=True, referencia_documental="Apuracao novembro validada",
                documentos_conciliados=True, codigos_receita_conferidos=True)
    campos = {campo: "0.00" for campo in CAMPOS_E310}
    campos.update(VL_TOT_DEBITOS_DIFAL="15.60",
                  VL_SLD_DEV_ANT_DIFAL="15.60", VL_RECOL_DIFAL="15.60")
    item["e310"] = {"IND_MOV_FCP_DIFAL": "1", **campos}
    resultado = preparar(d)
    erro = next(x for x in resultado["pendencias"] if x["codigo"] == "E316_E310_DIVERGENTE")
    assert erro["uf"] == "BA"
    assert "R$ 15.60" in erro["detalhe"]
    assert "R$ 0.00" in erro["detalhe"]
    assert "COD_REC" in erro["detalhe"]
    assert "BA" not in resultado["candidatos_por_uf"]
