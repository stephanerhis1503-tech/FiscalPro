"""Importacao E316 revisada: somente grupos aprovados, sem presumir pagamento."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime

import pytest
openpyxl = pytest.importorskip("openpyxl")

from src.sped.gerador_xml_e300_e310_e316 import modelo_conferencia_difal
from src.sped.gerador_xml_gnre_e316_lote import preparar_importacao_e316_gnre_revisada

CNPJ = "68119724000273"
CHAVE = "35261268119724000273550020000004371796289145"
HEADER = ("UF", "Código GNRE fonte", "Guias", "Total guias (R$)", "COD_OR E316",
          "COD_REC E316", "MES_REF (mmaaaa)", "Referência documental conferida",
          "Aprovar (SIM/NAO)", "Comentário")


def conciliacao():
    def guia(codigo, valor, controle):
        return {
            "uf": "AL", "cod_rec_gnre": codigo,
            "vl_or": valor, "dt_vcto": "17122026",
            "controle_gnre": controle, "chave_nf": CHAVE,
        }
    return {
        "tipo": "PRE_CONCILIACAO_GNRE_NAO_TRANSMITIR",
        "cnpj_empresa": CNPJ, "competencia": "12/2026",
        "guias_conciliadas": [
            guia("100102", "9.45", "001"),
            guia("100129", "0.70", "002"),
        ],
    }


def planilha(tmp_path, aprovacao_difal="SIM", aprovacao_fcp="SIM",
             codigo_difal="000", codigo_fcp="000"):
    arq = tmp_path / "e316-revisado.xlsx"
    wb = openpyxl.Workbook()
    sh = wb.active
    sh.title = "Codigos por UF"
    sh.append(HEADER)
    sh.append(["AL", "100102", 1, 9.45, codigo_difal, "100102", "122026",
               "GNRE AL vinculada XML 12/2026", aprovacao_difal, ""])
    sh.append(["AL", "100129", 1, 0.70, codigo_fcp, "100129", "122026",
               "FCP AL vinculado XML 12/2026", aprovacao_fcp, ""])
    wb.save(arq)
    return arq


def importar(path, declaracoes=None):
    return preparar_importacao_e316_gnre_revisada(
        path, conciliacao=conciliacao(),
        declaracoes_atuais=declaracoes or modelo_conferencia_difal(
            cnpj=CNPJ, competencia="12/2026", uf_origem="SP",
            ufs_destino=["AL"],
        ),
    )


def test_dois_grupos_mesma_uf_sem_duplicar(tmp_path):
    declaracoes = modelo_conferencia_difal(
        cnpj=CNPJ, competencia="12/2026", uf_origem="SP",
        ufs_destino=["AL"],
    )
    original = deepcopy(declaracoes)
    proposta, resumo = importar(planilha(tmp_path), declaracoes)
    assert resumo["qtd_guias"] == 2
    assert resumo["total"] == "10.15"
    assert resumo["qtd_grupos"] == 2
    assert resumo["pagamento_comprovado"] is False
    assert len(proposta["ufs"]["AL"]["e316"]) == 2
    assert proposta["ufs"]["AL"]["revisado"] is False
    assert proposta["ufs"]["AL"]["e310"] == original["ufs"]["AL"]["e310"]
    assert declaracoes == original


def test_nao_aprovado_fica_pendente(tmp_path):
    proposta, resumo = importar(planilha(tmp_path, aprovacao_fcp="NAO"))
    assert resumo["qtd_guias"] == 1
    assert len(proposta["ufs"]["AL"]["e316"]) == 1


def test_nao_inventa_codigo_or_rec_ou_aprovacao(tmp_path):
    with pytest.raises(ValueError, match="COD_OR"):
        importar(planilha(tmp_path, codigo_difal=""))
    with pytest.raises(ValueError, match="Nenhum grupo"):
        importar(planilha(tmp_path, aprovacao_difal="NAO", aprovacao_fcp="NAO"))


def test_bloqueia_lote_duplicado(tmp_path):
    primeira, _ = importar(planilha(tmp_path))
    with pytest.raises(ValueError, match="ja existem E316"):
        importar(planilha(tmp_path), primeira)


def test_nao_aceita_planilha_com_valor_editado(tmp_path):
    path=planilha(tmp_path)
    wb=openpyxl.load_workbook(path)
    wb["Codigos por UF"]["D2"]=100
    wb.save(path)
    with pytest.raises(ValueError, match="valor do grupo alterados"):
        importar(path)
