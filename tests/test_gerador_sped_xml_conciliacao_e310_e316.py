"""Conferencia DIFAL E310/E316 deve ser informativa e preservar declaracoes."""
from __future__ import annotations

from copy import deepcopy

from src.sped.gerador_xml_conciliacao_e310_e316 import (
    preparar_conferencia_e310_e316_por_uf,
    formatar_conferencia_e310_e316_por_uf,
)
from src.sped.gerador_xml_e300_e310_e316 import modelo_conferencia_difal

CNPJ = "68119724000273"


def dados():
    return modelo_conferencia_difal(
        cnpj=CNPJ, competencia="12/2026", uf_origem="SP",
        ufs_destino=["AL", "MG"],
    )


def triagens():
    return [{
        "uf_destino": "AL", "status": "C101_CANDIDATO_NAO_HOMOLOGADO",
        "valores_xml": {"vICMSUFDest": "9.45", "vFCPUFDest": "0.70"},
    }, {
        "uf_destino": "MG", "status": "C101_CANDIDATO_NAO_HOMOLOGADO",
        "valores_xml": {"vICMSUFDest": "15.60", "vFCPUFDest": "0.00"},
    }]


def test_compara_uf_com_e316_sem_zerar_e310_pendente():
    d = dados()
    d["ufs"]["AL"]["e316"] = [
        {"VL_OR": "9.45"}, {"VL_OR": "0.70"},
    ]
    inicial = deepcopy(d)
    resultado = preparar_conferencia_e310_e316_por_uf(
        declaracoes=d, triagens=triagens(), cnpj=CNPJ, competencia="12/2026",
    )
    assert resultado["por_uf"]["AL"]["total_e316"] == "10.15"
    assert resultado["por_uf"]["AL"]["diferenca_documental_xml_e316"] == "0.00"
    assert resultado["por_uf"]["AL"]["e310_recolher"] is None
    assert resultado["por_uf"]["MG"]["diferenca_documental_xml_e316"] == "15.60"
    assert resultado["totais"]["e316"] == "10.15"
    assert resultado["nenhum_campo_foi_alterado"] is True
    assert d == inicial
    texto = formatar_conferencia_e310_e316_por_uf(resultado)
    assert "E310 PENDENTE" in texto
    assert "NAO TRANSMITIR" in texto


def test_compara_e310_explicito_sem_inferir_outros_campos():
    d = dados()
    d["ufs"]["AL"]["e316"] = [{"VL_OR": "10.15"}]
    for campo in ("VL_RECOL_DIFAL", "DEB_ESP_DIFAL", "VL_RECOL_FCP", "DEB_ESP_FCP"):
        d["ufs"]["AL"]["e310"][campo] = "0.00"
    d["ufs"]["AL"]["e310"]["VL_RECOL_DIFAL"] = "9.45"
    d["ufs"]["AL"]["e310"]["VL_RECOL_FCP"] = "0.70"
    resultado = preparar_conferencia_e310_e316_por_uf(
        declaracoes=d, triagens=triagens(), cnpj=CNPJ, competencia="12/2026",
    )
    assert resultado["por_uf"]["AL"]["diferenca_e310_e316"] == "0.00"
    assert resultado["por_uf"]["MG"]["e310_recolher"] is None
