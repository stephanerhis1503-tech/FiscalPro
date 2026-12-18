"""Datas DT_A_P do CT-e: cruzamento TXT PVA com XMLs, sem inferencia."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from src.sped.gerador_xml_datas_cte_pva import preparar_datas_cte_pva
from src.sped.gerador_xml_referencia_pva import ReferenciaPVA

CNPJ = "68119724000273"


def _fontes():
    ctes = [
        SimpleNamespace(
            chave="1"*44, modelo="57", direcao="ENTRADA",
            situacao="AUTORIZADA", numero="177224433",
            emissao="2026-11-25T10:30:00-03:00", data_entrada_efetiva="",
        ),
        SimpleNamespace(
            chave="2"*44, modelo="57", direcao="ENTRADA",
            situacao="AUTORIZADA", numero="178437033",
            emissao="2026-11-27T10:30:00-03:00", data_entrada_efetiva="",
        ),
    ]
    referencia = ReferenciaPVA(
        cnpj=CNPJ, competencia="11/2026", uf="SP", total_linhas=10,
        contagem={"D100": 2}, chaves_d100=[doc.chave for doc in ctes],
        d100_por_chave={
            ctes[0].chave: {"DT_DOC": "25112026", "DT_A_P": "25112026"},
            ctes[1].chave: {"DT_DOC": "27112026", "DT_A_P": "27112026"},
        },
    )
    return referencia, ctes


def _propor(ref, ctes, **kw):
    return preparar_datas_cte_pva(
        ref, ctes, cnpj=CNPJ, competencia="11/2026", uf="SP", **kw,
    )


def test_data_pva_xml_emissao_e_confirmacao_em_lote_sem_mutar():
    referencia, ctes = _fontes()
    antes = deepcopy((referencia, ctes))
    propostas, info = _propor(referencia, ctes)
    assert propostas == {ctes[0].chave: "25/11/2026", ctes[1].chave: "27/11/2026"}
    assert info["ctes_conciliados"] == 2
    assert info["datas_novas"] == 2
    assert info["credito_e110_alterado"] is False
    assert (referencia, ctes) == antes


def test_reexecucao_preserva_datas_confirmadas():
    referencia, ctes = _fontes()
    datas = {doc.chave: doc.emissao[:10][8:] + "/" +
             doc.emissao[:10][5:7] + "/" + doc.emissao[:4] for doc in ctes}
    propostas, info = _propor(referencia, ctes, datas_confirmadas=datas)
    assert propostas == {}
    assert info["datas_preservadas"] == 2


def test_data_prestacao_diferente_da_emissao_bloqueia_lote():
    referencia, ctes = _fontes()
    referencia.d100_por_chave[ctes[1].chave]["DT_A_P"] = "28112026"
    with pytest.raises(ValueError, match="diferente da emissao"):
        _propor(referencia, ctes)


def test_nao_sobrescreve_data_confirmada_divergente():
    referencia, ctes = _fontes()
    anterior = {ctes[0].chave: "26/11/2026"}
    with pytest.raises(ValueError, match="nao sobrescrever"):
        _propor(referencia, ctes, datas_confirmadas=anterior)
    assert anterior[ctes[0].chave] == "26/11/2026"


def test_chave_faltante_bloqueia_tudo():
    referencia, ctes = _fontes()
    referencia.chaves_d100.pop()
    with pytest.raises(ValueError, match="D100 do PVA incompletos ou duplicados"):
        _propor(referencia, ctes)


def test_documento_nao_autorizado_bloqueia():
    referencia, ctes = _fontes()
    ctes[0].situacao = "REVISAR_SEM_PROTOCOLO"
    with pytest.raises(ValueError, match="nao autorizado"):
        _propor(referencia, ctes)


def test_data_documento_pva_divergente_bloqueia():
    referencia, ctes = _fontes()
    referencia.d100_por_chave[ctes[0].chave]["DT_DOC"] = "24112026"
    with pytest.raises(ValueError, match="DT_DOC"):
        _propor(referencia, ctes)
