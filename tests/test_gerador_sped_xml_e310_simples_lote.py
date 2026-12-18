"""O E310 assistido nao pode presumir saldos ou aceitar UFs divergentes."""
from __future__ import annotations

from copy import deepcopy

import pytest
openpyxl = pytest.importorskip("openpyxl")

from src.sped.gerador_xml_e300_e310_e316 import modelo_conferencia_difal
from src.sped.gerador_xml_e310_simples_lote import preparar_e310_simplificado_lote

CNPJ = "68119724000273"
CHAVE = "35261268119724000273550020000004371796289145"


def declaracoes():
    d = modelo_conferencia_difal(
        cnpj=CNPJ, competencia="12/2026", uf_origem="SP",
        ufs_destino=["AL", "BA"],
    )
    d["ufs"]["AL"]["e316"] = [
        {"VL_OR": "9.45", "COD_OR": "000", "DT_VCTO": "17122026",
         "COD_REC": "100102", "NUM_PROC": "", "IND_PROC": "",
         "PROC": "", "TXT_COMPL": "GNRE AL", "MES_REF": "122026",
         "referencia_documental": "GNRE AL 001 - XML dezembro 2026",
         "documentacao_validada": True},
        {"VL_OR": "0.70", "COD_OR": "000", "DT_VCTO": "17122026",
         "COD_REC": "100129", "NUM_PROC": "", "IND_PROC": "",
         "PROC": "", "TXT_COMPL": "GNRE AL FCP", "MES_REF": "122026",
         "referencia_documental": "GNRE AL FCP - XML dezembro 2026",
         "documentacao_validada": True},
    ]
    d["ufs"]["BA"]["e316"] = [
        {"VL_OR": "100.00", "COD_OR": "000", "DT_VCTO": "17122026",
         "COD_REC": "100102", "NUM_PROC": "", "IND_PROC": "",
         "PROC": "", "TXT_COMPL": "GNRE BA", "MES_REF": "122026",
         "referencia_documental": "GNRE BA 001 - XML dezembro 2026",
         "documentacao_validada": True},
    ]
    return d


def triagens():
    return [
        {"uf_destino": "AL", "status": "C101_CANDIDATO_NAO_HOMOLOGADO",
         "valores_xml": {"vICMSUFDest": "9.45", "vFCPUFDest": "0.70"}},
        {"uf_destino": "BA", "status": "C101_CANDIDATO_NAO_HOMOLOGADO",
         "valores_xml": {"vICMSUFDest": "200.00", "vFCPUFDest": "0.00"}},
    ]


def xlsx(tmp_path, *, aprovar_al="SIM", aprovar_ba="NAO", controles=("SIM",) * 4):
    path = tmp_path / "e310.xlsx"
    wb = openpyxl.Workbook()
    sh = wb.active
    sh.title = "E310 Revisao"
    sh.append(["titulo"])
    sh.append([
        "UF", "DIFAL XML (R$)", "FCP XML (R$)",
        "E316 memor. (R$)", "Dif. XML-E316 (R$)", "Situacao",
        "XML/eventos/devolucoes completos?",
        "Saldo anterior zero comprovado?",
        "Sem outros creditos/ajustes/deducoes?",
        "E316 receita e vencimento conferidos?",
        "Referencia documental E310", "Aprovar E310 (SIM/NAO)",
    ])
    sh.append(["AL", 9.45, 0.70, 10.15, 0, "CONCILIADO",
               *controles, "Revisao EFD anterior e guias AL", aprovar_al])
    sh.append(["BA", 200, 0, 100, 100, "DIVERGENTE",
               "NAO", "NAO", "NAO", "NAO", "", aprovar_ba])
    wb.save(path)
    return path


def importar(path, d=None):
    return preparar_e310_simplificado_lote(
        path, cnpj=CNPJ, competencia="12/2026", uf_origem="SP",
        triagens=triagens(), declaracoes_atuais=d if d is not None else declaracoes(),
    )


def test_somente_uf_conciliada_com_quatro_controles_e_referencia(tmp_path):
    d = declaracoes()
    original = deepcopy(d)
    proposta, resumo = importar(xlsx(tmp_path), d)
    assert resumo["ufs_aprovadas"] == ["AL"]
    assert resumo["quantidade_ufs_aprovadas"] == 1
    assert resumo["total_recolher_e310"] == "10.15"
    assert "BA" in resumo["ufs_ainda_pendentes"]
    e310 = proposta["ufs"]["AL"]["e310"]
    assert e310["VL_RECOL_DIFAL"] == "9.45"
    assert e310["VL_RECOL_FCP"] == "0.70"
    assert e310["VL_SLD_CRED_ANT_DIFAL"] == "0.00"
    assert proposta["ufs"]["AL"]["revisado"] is True
    assert proposta["ufs"]["BA"] == original["ufs"]["BA"]
    assert d == original


def test_sem_controles_nao_confirma_zeros(tmp_path):
    path = xlsx(tmp_path, controles=("SIM", "NAO", "SIM", "SIM"))
    with pytest.raises(ValueError, match="quatro controles"):
        importar(path)


def test_uf_com_xml_diferente_de_e316_nao_aprova(tmp_path):
    path = xlsx(tmp_path, aprovar_ba="SIM")
    with pytest.raises(ValueError, match="diferenca entre XMLs e E316"):
        importar(path)


def test_nao_sobrescreve_e310_existente(tmp_path):
    d = declaracoes()
    d["ufs"]["AL"]["e310"]["VL_RECOL_DIFAL"] = "9.45"
    with pytest.raises(ValueError, match="campos preenchidos"):
        importar(xlsx(tmp_path), d)


def test_sem_sim_nao_importa(tmp_path):
    with pytest.raises(ValueError, match="Nenhuma UF foi aprovada"):
        importar(xlsx(tmp_path, aprovar_al="NAO"))


def test_valor_excel_trocado_nao_importa(tmp_path):
    path = xlsx(tmp_path)
    wb = openpyxl.load_workbook(path)
    wb["E310 Revisao"]["B3"] = 9.44
    wb.save(path)
    with pytest.raises(ValueError, match="referencias XML/E316 alteradas"):
        importar(path)
