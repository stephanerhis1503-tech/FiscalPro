"""Testes sinteticos de importacao assistida de E310/E316 sem inferir guia."""
from copy import deepcopy
from decimal import Decimal

import pytest

from src.sped.gerador_xml_e300_e310_e316 import modelo_conferencia_difal
from src.sped.gerador_xml_importacao_difal_pva import preparar_proposta_difal_pva
from src.sped.gerador_xml_referencia_pva import ReferenciaPVA

CNPJ_TESTE = "00000000000000"


def _referencia():
    campos_e310 = {
        "IND_MOV_FCP_DIFAL": "1",
        "VL_SLD_CRED_ANT_DIFAL": "0",
        "VL_TOT_DEBITOS_DIFAL": "15,60",
        "VL_OUT_DEB_DIFAL": "0",
        "VL_TOT_CREDITOS_DIFAL": "0",
        "VL_OUT_CRED_DIFAL": "0",
        "VL_SLD_DEV_ANT_DIFAL": "15,60",
        "VL_DEDUCOES_DIFAL": "0",
        "VL_RECOL_DIFAL": "15,60",
        "VL_SLD_CRED_TRANSPORTAR_DIFAL": "0",
        "DEB_ESP_DIFAL": "0",
        "VL_SLD_CRED_ANT_FCP": "0",
        "VL_TOT_DEB_FCP": "0",
        "VL_OUT_DEB_FCP": "0",
        "VL_TOT_CRED_FCP": "0",
        "VL_OUT_CRED_FCP": "0",
        "VL_SLD_DEV_ANT_FCP": "0",
        "VL_DEDUCOES_FCP": "0",
        "VL_RECOL_FCP": "0",
        "VL_SLD_CRED_TRANSPORTAR_FCP": "0",
        "DEB_ESP_FCP": "0",
    }
    def guia(vencimento):
        return {
            "cod_or": "003", "valor": Decimal("7.80"),
            "vencimento": vencimento, "cod_rec": "100102",
            "mes_ref": "112026",
            "campos": {
                "COD_OR": "003", "VL_OR": "7,80",
                "DT_VCTO": vencimento, "COD_REC": "100102",
                "NUM_PROC": "", "IND_PROC": "", "PROC": "",
                "TXT_COMPL": "", "MES_REF": "112026",
            },
        }
    return ReferenciaPVA(
        cnpj=CNPJ_TESTE, competencia="11/2026", uf="SP",
        total_linhas=25, contagem={},
        ufs={"MG": {"e310": [{
            "indicador": "1", "debitos": Decimal("15.60"),
            "a_recolher": Decimal("15.60"), "campos": campos_e310,
        }], "e316": [guia("02122026"), guia("07122026")]}},
    )


def _declaracoes():
    return modelo_conferencia_difal(
        cnpj=CNPJ_TESTE, competencia="11/2026", uf_origem="SP",
        ufs_destino=["MG"],
    )


def test_importa_difal_conferido_uma_vez_sem_alterar_origem():
    pva, atual = _referencia(), _declaracoes()
    pva_antes, antes = deepcopy(pva), deepcopy(atual)
    novo = preparar_proposta_difal_pva(
        pva, atual,
        triagens=[{"uf_destino": "MG"}],
        comprovantes_conferidos=True,
    )
    mg = novo["ufs"]["MG"]
    assert mg["revisado"] is True
    assert mg["e310"]["IND_MOV_FCP_DIFAL"] == "1"
    assert len(mg["e316"]) == 2
    assert [x["DT_VCTO"] for x in mg["e316"]] == ["02122026", "07122026"]
    assert sum(Decimal(x["VL_OR"].replace(",", ".")) for x in mg["e316"]) == Decimal("15.60")
    assert atual == antes
    assert pva == pva_antes


def test_nao_importa_sem_comprovantes_ou_com_alertas():
    pva, atual = _referencia(), _declaracoes()
    with pytest.raises(ValueError, match="confirmacao"):
        preparar_proposta_difal_pva(pva, atual)
    pva.alertas = ["MG: IND_MOV inconsistente"]
    with pytest.raises(ValueError, match="alertas"):
        preparar_proposta_difal_pva(pva, atual, comprovantes_conferidos=True)


def test_nao_importa_cnpj_competencia_uf_ou_destinos_diferentes():
    pva, atual = _referencia(), _declaracoes()
    for campo, valor in (("cnpj_empresa", "11111111111111"),
                         ("competencia", "12/2026"), ("uf_origem", "MG")):
        copiado = deepcopy(atual)
        copiado[campo] = valor
        with pytest.raises(ValueError, match="correspondem"):
            preparar_proposta_difal_pva(pva, copiado, comprovantes_conferidos=True)
    with pytest.raises(ValueError, match="UFs do TXT nao conferem"):
        preparar_proposta_difal_pva(
            pva, atual, triagens=[{"uf_destino": "RJ"}],
            comprovantes_conferidos=True,
        )


def test_nao_sobrescreve_guia_nem_campo_e310_preenchido():
    pva, atual = _referencia(), _declaracoes()
    atual["ufs"]["MG"]["e316"] = [{"VL_OR": "7,80"}]
    with pytest.raises(ValueError, match="nao sobrescrever"):
        preparar_proposta_difal_pva(pva, atual, comprovantes_conferidos=True)


def test_exige_total_da_guia_e_indicador_revisado():
    pva, atual = _referencia(), _declaracoes()
    pva.ufs["MG"]["e310"][0]["campos"]["IND_MOV_FCP_DIFAL"] = "0"
    with pytest.raises(ValueError, match="IND_MOV"):
        preparar_proposta_difal_pva(pva, atual, comprovantes_conferidos=True)
    pva = _referencia()
    pva.ufs["MG"]["e316"][1]["campos"]["VL_OR"] = "8,80"
    with pytest.raises(ValueError, match="nao concilia"):
        preparar_proposta_difal_pva(pva, atual, comprovantes_conferidos=True)
