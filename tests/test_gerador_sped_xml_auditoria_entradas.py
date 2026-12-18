"""Regressao da auditoria de entradas 12/2026 sem supor direito a credito."""
from copy import deepcopy

from src.sped.gerador_xml_auditoria_entradas import (
    auditar_icms_entradas, formatar_auditoria_entradas,
)
from tests.test_gerador_sped_xml_txt_rascunho import previa


def _base():
    p = previa()
    entrada = p["documentos"][0]
    entrada["chave"] = "3" * 44
    entrada["c100"].update({
        "CHV_NFE": "3" * 44, "COD_SIT": "00", "VL_ICMS": "0.00",
    })
    entrada["c170"][0].update({"VL_ICMS": "0.00", "CST_ICMS": "041"})
    entrada["c190"][0].update({
        "REG": "C190", "VL_OPR": "37049.16", "VL_ICMS": "0.00",
    })
    return p


def test_entrada_zerada_conta_cfop_cst_sem_credito():
    p = _base()
    antes = deepcopy(p)
    resultado = auditar_icms_entradas(p, verificar_xml_origem=False)
    assert resultado["contagem"]["nfe_entrada"] == 1
    assert resultado["contagem"]["sem_icms_c100"] == 1
    assert resultado["por_cfop"]["2152"]["nfes"] == 1
    assert resultado["por_cst"]["041"]["nfes"] == 1
    assert resultado["icms_c100_total_observado"] == "0.00"
    assert resultado["credito_apropriado"] is None
    assert resultado["apto_transmitir"] is False
    assert p == antes
    assert "Nenhum credito foi apropriado" in formatar_auditoria_entradas(resultado)


def test_entrada_icms_documental_sem_apropriar():
    p = _base()
    entrada = p["documentos"][0]
    entrada["c100"]["VL_ICMS"] = "10.00"
    entrada["c190"][0]["VL_ICMS"] = "10.00"
    entrada["c170"][0]["VL_ICMS"] = "10.00"
    r = auditar_icms_entradas(p, verificar_xml_origem=False)
    assert r["icms_c190_total_legivel"] == "10.00"
    assert r["documentos"][0]["situacao"] == "ICMS_DESTACADO_REVISAR_DIREITO_CREDITO"
    assert r["credito_apropriado"] is None


def test_detecta_divergencia_entre_c100_c170_c190():
    p = _base()
    p["documentos"][0]["c100"]["VL_ICMS"] = "10.00"
    p["documentos"][0]["c170"][0]["VL_ICMS"] = "5.00"
    r = auditar_icms_entradas(p, verificar_xml_origem=False)
    assert r["contagem"]["com_inconsistencias"] == 1
    codigos = {a["codigo"] for a in r["achados"]}
    assert {"C100_C190_DIVERGENTES", "C170_C190_DIVERGENTES"} <= codigos


def test_lote_multiplos_cfops_agrupa_sem_duplicar_nfe():
    p = _base()
    primeiro = p["documentos"][0]
    primeiro["c190"].append({
        "REG": "C190", "CFOP": "1949", "CST_ICMS": "041",
        "VL_OPR": "1.00", "VL_ICMS": "0.00",
    })
    segundo = deepcopy(primeiro)
    segundo["chave"] = "4" * 44
    segundo["c100"]["CHV_NFE"] = "4" * 44
    segundo["c100"]["NUM_DOC"] = "330"
    segundo["c190"] = [{
        "REG": "C190", "CFOP": "2949", "CST_ICMS": "041",
        "VL_OPR": "4.00", "VL_ICMS": "0.00",
    }]
    p["documentos"].append(segundo)
    r = auditar_icms_entradas(p, verificar_xml_origem=False)
    assert r["contagem"]["nfe_entrada"] == 2
    assert r["por_cfop"]["2152"]["nfes"] == 1
    assert r["por_cfop"]["1949"]["nfes"] == 1
    assert r["por_cfop"]["2949"]["nfes"] == 1
    assert r["credito_apropriado"] is None


def test_nao_finge_xml_original_conferido_sem_acesso():
    p = _base()
    p["documentos"][0]["origem"] = "/arquivo/nao-existente.xml"
    r = auditar_icms_entradas(p, verificar_xml_origem=True)
    assert r["contagem"]["xml_indisponiveis"] == 1
    assert r["contagem"]["xml_conferidos"] == 0
    assert any("nao puderam ser relidos" in x for x in r["observacoes"])
