"""GNRE Excel: conferência por CNPJ, NF-e, UF, valor e vencimento."""
from __future__ import annotations

from datetime import datetime
from copy import deepcopy

import pytest
openpyxl = pytest.importorskip("openpyxl")

from src.sped.gerador_xml_gnre_planilha import (
    preparar_conciliacao_gnre_planilha, formatar_conciliacao_gnre_planilha,
)

CNPJ = "68119724000273"
CHAVE = "35261268119724000273550020000004371796289145"
assert len(CHAVE) == 44
HEADER = (
    "CNPJ emitente", "UF", "Código GNRE", "Doc. de origem",
    "Chave NF-e (guia)", "Valor principal (R$)", "Vencimento",
    "Nº controle GNRE", "Vínculo com XML",
    "Chave NF-e conciliada", "Valor XML (R$)", "Situação",
    "Pagamento", "Nome PDF (no ZIP)",
)


def planilha(tmp_path, linhas):
    arq = tmp_path / "gnre.xlsx"
    wb = openpyxl.Workbook()
    aba = wb.active
    aba.title = "GNRE Filial SP"
    aba.append(["titulo"])
    aba.append(list(HEADER))
    for linha in linhas:
        aba.append(linha)
    wb.save(arq)
    return arq


def guia(*, chave=CHAVE, cnpj=CNPJ, controle="0000000203758427",
         codigo="100102", valor=9.45, situacao="CONFERE_XML"):
    return (
        cnpj, "AL", codigo, chave, chave, valor,
        datetime(2026, 12, 17), controle,
        "CONFERE_VALOR" if situacao == "CONFERE_XML" else "SEM_MATCH_NA_PREVIA",
        chave, valor, situacao,
        "SEM COMPROVANTE DE PAGAMENTO", "guia.pdf",
    )


def xmls():
    return [{
        "chave": CHAVE, "uf_destino": "AL",
        "c101_candidato": {"VL_ICMS_UF_DEST": "9.45", "VL_FCP_UF_DEST": "0.70"},
    }]


def importar(arq, xml=None):
    return preparar_conciliacao_gnre_planilha(
        arq, cnpj=CNPJ, competencia="12/2026",
        triagens=xmls() if xml is None else xml,
    )


def test_cruza_uma_guia_e_deixa_outra_em_revisao(tmp_path):
    triagens = xmls()
    antes = deepcopy(triagens)
    g = guia()
    r = guia(controle="0002", situacao="NF_E_CANCELADA")
    retorno = importar(planilha(tmp_path, [g, r]), triagens)
    assert retorno["quantidade_conciliadas"] == 1
    assert retorno["quantidade_em_revisao"] == 1
    assert retorno["por_uf"]["AL"]["total_difal"] == "9.45"
    assert retorno["documentacao_e316_validada"] is False
    assert retorno["pagamento_comprovado"] is False
    painel = formatar_conciliacao_gnre_planilha(retorno)
    assert "Guias em revisao (NAO importar E316): 1" in painel
    assert "Guia nao comprova pagamento." in painel
    assert "Nao assinar ou transmitir" in painel
    assert triagens == antes


def test_credito_fcp_e_guia_duplicada(tmp_path):
    p = planilha(tmp_path, [guia(), guia(controle="002", codigo="100129", valor=0.70)])
    retorno = importar(p)
    assert retorno["quantidade_conciliadas"] == 2
    assert retorno["por_uf"]["AL"]["total_fcp"] == "0.70"
    p2 = planilha(tmp_path, [guia(), guia()])
    with pytest.raises(ValueError, match="duplicado"):
        importar(p2)


def test_cnpj_ou_valor_divergente_bloqueia(tmp_path):
    with pytest.raises(ValueError, match="CNPJ"):
        importar(planilha(tmp_path, [guia(cnpj="68119724000192")]))
    with pytest.raises(ValueError, match="nao confere"):
        importar(planilha(tmp_path, [guia(valor=11.50)]))


def test_guia_nao_conciliada_nao_gera_lancamento(tmp_path):
    arquivo = planilha(tmp_path, [guia(situacao="NAO_LOCALIZADA_PREVIA")])
    with pytest.raises(ValueError, match="Nenhuma GNRE conciliada"):
        importar(arquivo)


def test_guia_so_com_numero_nf_vincula_xml_sem_inventar_chave_na_guia(tmp_path):
    # GNRE de CE/MG pode informar apenas numero da NF-e, como ocorre na
    # planilha real: o XML completa a verificacao de identidade.
    g = list(guia())
    g[3] = "437"  # nNF da chave de teste
    g[4] = None
    dados = importar(planilha(tmp_path, [g]))
    assert dados["quantidade_conciliadas"] == 1
    assert dados["quantidade_vinculo_por_numero"] == 1
    item = dados["guias_conciliadas"][0]
    assert item["chave_nf"] == CHAVE
    assert item["chave_completa_na_guia"] is False
    assert item["doc_origem"] == "437"
    assert item["origem_vinculo"] == "NUMERO_NFE_GNRE_CONCILIADO_COM_XML"
    assert dados["pagamento_comprovado"] is False


def test_guia_sem_chave_numero_incorreto_bloqueia(tmp_path):
    g = list(guia())
    g[3] = "425"
    g[4] = None
    with pytest.raises(ValueError, match="numero da NF-e"):
        importar(planilha(tmp_path, [g]))


def test_guia_com_chave_divergente_nao_usa_numero_para_contornar(tmp_path):
    g = list(guia())
    g[3] = "437"
    g[4] = "35261268119724000273550020000004371796289146"
    with pytest.raises(ValueError, match="chaves NF-e divergentes"):
        importar(planilha(tmp_path, [g]))
