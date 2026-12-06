"""Auditoria de JSON antigo: leitura sem reescrita, sem importar creditos."""
from copy import deepcopy
import json

import pytest

from src.sped.gerador_xml_auditoria_previa_historica import (
    auditar_previa_historica,
    auditar_arquivo_previa_historica,
    formatar_auditoria_previa_historica,
)
from tests.test_gerador_sped_xml_txt_rascunho import previa


def _historica():
    p = previa()
    p["diagnostico_fechamento"] = {
        "cnpj_empresa": p["cnpj"], "competencia": p["competencia"], "uf": p["uf"],
        "qtd_bloqueios": 3,
        "pendencias": [
            {"codigo": "CTE_SEM_DATA", "registro": "D100",
             "mensagem": "Data nao confirmada", "proxima_acao": "Conferir data",
             "criticidade": "BLOQUEIO"},
            {"codigo": "CTE_CREDITO_NAO_CLASSIFICADO", "registro": "D100/D190",
             "mensagem": "Credito nao classificado", "proxima_acao": "Conferir direito",
             "criticidade": "BLOQUEIO"},
            {"codigo": "NFE_SEM_CTE", "registro": "C/D",
             "mensagem": "Conferir vinculo frete", "proxima_acao": "Conferir modalidade",
             "criticidade": "CONFERIR"},
            {"codigo": "PVA_PENDENTE", "registro": "Geral",
             "mensagem": "PVA pendente", "proxima_acao": "Validar",
             "criticidade": "BLOQUEIO"},
        ],
    }
    p["resumo"] = {
        "nfe_referenciadas_fora_lote": ["a", "b"],
        "transportes_cte": {
            "nfes_sem_cte_correspondente_no_lote": ["c"],
        },
    }
    return p


def test_historico_identifica_conferir_separado_de_bloqueio():
    p = _historica()
    antes = deepcopy(p)
    r = auditar_previa_historica(p)
    assert r["apontamentos_historicos"] == 4
    assert r["bloqueios_historicos"] == 3
    assert r["conferencias_historicas"] == 1
    assert r["codigos_distintos"] == 4
    assert r["referencias_nf_fora_lote"] == 2
    assert r["nfes_sem_cte_no_lote"] == 1
    assert r["reauditoria_cde"]["bloqueios"] > 0
    assert r["xmls_reprocessados"] is False
    assert r["apto_pva"] is False
    assert r["apto_transmitir"] is False
    assert p == antes
    assert "NAO foram reprocessados" in formatar_auditoria_previa_historica(r)


def test_abertura_json_arquivo_nao_altera_bytes(tmp_path):
    p = _historica()
    arquivo = tmp_path / "antiga.json"
    arquivo.write_text(json.dumps(p, ensure_ascii=False), encoding="utf-8")
    antes = arquivo.read_bytes()
    r = auditar_arquivo_previa_historica(arquivo)
    assert r["documentos_nfe"] == len(p["documentos"])
    assert arquivo.read_bytes() == antes


@pytest.mark.parametrize("alteracao", [
    {"apto_gerar_txt": True},
    {"tipo": "SESSAO_GERADOR_SPED_XML"},
    {"cnpj": "999"},
])
def test_snapshots_inseguros_rejeitados(alteracao):
    p = _historica()
    p.update(alteracao)
    with pytest.raises(ValueError):
        auditar_previa_historica(p)


def test_diagnostico_de_outro_periodo_e_rejeitado():
    p = _historica()
    p["diagnostico_fechamento"]["competencia"] = "10/2026"
    with pytest.raises(ValueError, match="outro CNPJ"):
        auditar_previa_historica(p)


def test_resumo_campos_distingue_json_antigo_de_fiscal():
    p = _historica()
    r = auditar_previa_historica(p)
    detalhamento = r["reauditoria_cde"]
    assert detalhamento["qtd_verificar_reprocessamento_xml"] == sum(
        qtd for campo, qtd in detalhamento["por_campo"].items()
        if campo in ("C190.VL_RED_BC", "D100.TP_CTE",
                     "D100.COD_MUN_ORIG", "D100.COD_MUN_DEST")
    )
    assert detalhamento["qtd_tributacao_d190_a_revisar"] == sum(
        qtd for campo, qtd in detalhamento["por_campo"].items()
        if campo in ("D190.CST_ICMS", "D190.VL_BC_ICMS",
                     "D190.VL_ICMS", "D190.VL_RED_BC")
    )
    assert detalhamento["qtd_e110_a_documentar"] > 0
    texto = formatar_auditoria_previa_historica(r)
    assert "POR CAMPO - ORIGEM DO BLOQUEIO" in texto
    assert "SEPARACAO OPERACIONAL" in texto
    assert "Nao" not in r["tipo"]
    assert r["apto_pva"] is False


def test_correcao_nao_inferida_de_campo_ausente():
    p = _historica()
    originais = deepcopy(p)
    p["transportes_d100"][0]["d190"][0]["VL_ICMS"] = "REVISAR_CREDITO"
    r = auditar_previa_historica(p)
    assert r["reauditoria_cde"]["qtd_tributacao_d190_a_revisar"] > 0
    assert p["transportes_d100"][0]["d190"][0]["VL_ICMS"] == "REVISAR_CREDITO"
    assert r["xmls_reprocessados"] is False
    assert r["apto_transmitir"] is False
