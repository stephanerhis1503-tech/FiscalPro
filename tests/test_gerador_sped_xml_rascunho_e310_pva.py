"""E310 PVA e apenas referencia de revisao, sem novas obrigacoes fiscais."""
from copy import deepcopy
from decimal import Decimal

import pytest

from src.sped.gerador_xml_e300_e310_e316 import (
    CAMPOS_E310, modelo_conferencia_difal, preparar_e300_e310_e316,
)
from src.sped.gerador_xml_importacao_difal_pva import preparar_rascunho_e310_pva
from src.sped.gerador_xml_referencia_pva import ReferenciaPVA


def referencia(ufs=("MG", "RJ")):
    grupos = {}
    for uf in ufs:
        campos = {campo: "0,00" for campo in CAMPOS_E310}
        campos.update({
            "IND_MOV_FCP_DIFAL": "0",
            "VL_TOT_DEBITOS_DIFAL": "12,40",
            "VL_SLD_DEV_ANT_DIFAL": "12,40",
            "VL_RECOL_DIFAL": "12,40",
        })
        grupos[uf] = {"e310": [{
            "campos": campos, "indicador": "0",
            "a_recolher": Decimal("12.40"), "debitos": Decimal("12.40"),
        }], "e316": []}
    return ReferenciaPVA(
        cnpj="68119724000273", competencia="12/2026", uf="SP",
        total_linhas=2000, contagem={}, ufs=grupos,
    )


def declaracoes(ufs=("MG", "RJ")):
    return modelo_conferencia_difal(
        cnpj="68119724000273", competencia="12/2026",
        uf_origem="SP", ufs_destino=list(ufs),
    )


def test_recupera_18_ufs_sem_gerar_guias_nem_aprovar():
    ufs = ("MG", "RJ", "BA", "AL", "AM", "GO", "MS", "MA", "PB",
           "PE", "PR", "RS", "SC", "ES", "DF", "MT", "CE", "SE")
    ref, antigo = referencia(ufs), declaracoes(ufs)
    antes = deepcopy(antigo)
    novo, resumo = preparar_rascunho_e310_pva(ref, antigo)
    assert len(resumo["ufs_rascunho"]) == 18
    assert len(resumo["indicadores_propostos_1"]) == 18
    assert resumo["aprovacoes_efetuadas"] == 0
    assert novo["ufs"]["MG"]["e310"]["IND_MOV_FCP_DIFAL"] == "1"
    assert all(not item["revisado"] and item["e316"] == []
               for item in novo["ufs"].values())
    assert antigo == antes
    memoria = preparar_e300_e310_e316(
        cnpj=ref.cnpj, competencia=ref.competencia, uf_origem=ref.uf,
        declaracoes=novo, triagens=[{"uf_destino": x} for x in ufs],
    )
    assert memoria["candidatos_por_uf"] == {}


def test_preserva_e316_preexistente_sem_alterar_conteudo():
    ref, atual = referencia(), declaracoes()
    atual["ufs"]["MG"]["e316"] = [{
        "COD_OR": "003", "COD_REC": "100102", "VL_OR": "5.00",
        "referencia_documental": "GNRE original conferida",
        "documentacao_validada": True,
    }]
    original = deepcopy(atual["ufs"]["MG"]["e316"])
    novo, resumo = preparar_rascunho_e310_pva(ref, atual)
    assert novo["ufs"]["MG"]["e316"] == original
    assert resumo["ufs_e316_divergentes"] == ["MG"]


def test_nao_sobrescreve_e310_existente():
    ref, atual = referencia(), declaracoes()
    atual["ufs"]["MG"]["e310"]["VL_RECOL_DIFAL"] = "9,00"
    with pytest.raises(ValueError, match="nao sobrescrever"):
        preparar_rascunho_e310_pva(ref, atual)


def test_rejeita_periodo_ou_uf_diferentes():
    ref, atual = referencia(), declaracoes()
    atual["competencia"] = "11/2026"
    with pytest.raises(ValueError, match="diferentes"):
        preparar_rascunho_e310_pva(ref, atual)


def test_nao_corrige_indicador_sem_movimento():
    ref, atual = referencia(), declaracoes()
    for grupo in ref.ufs.values():
        for campo in ("VL_TOT_DEBITOS_DIFAL", "VL_SLD_DEV_ANT_DIFAL", "VL_RECOL_DIFAL"):
            grupo["e310"][0]["campos"][campo] = "0"
    novo, resumo = preparar_rascunho_e310_pva(ref, atual)
    assert resumo["indicadores_propostos_1"] == []
    assert novo["ufs"]["MG"]["e310"]["IND_MOV_FCP_DIFAL"] == "0"
