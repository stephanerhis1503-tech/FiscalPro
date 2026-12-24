"""Triagem operacional de pendencias fiscais sem declarar erro por falta de CT-e."""
from pathlib import Path
import pytest

from src.sped.gerador_xml_previa import montar_previa_sped_xml
from src.sped.gerador_xml_painel_fechamento import consolidar_bloqueios_sped_xml
from src.sped.gerador_xml_triagem_pendencias import (
    triagem_prioritaria_efd, formatar_triagem_prioritaria_efd,
)
from tests.test_gerador_sped_xml_fechamento import transferencia, EMPRESA, CHAVE


def _preparar(tmp_path):
    (tmp_path / "transferencia.xml").write_bytes(transferencia())
    previa = montar_previa_sped_xml(
        [tmp_path], EMPRESA, "11/2026", "SP", {CHAVE: "09/11/2026"},
    )
    return previa


def test_triagem_nao_perde_bloqueios_ou_liberacao(tmp_path: Path):
    previa = _preparar(tmp_path)
    painel = consolidar_bloqueios_sped_xml(previa)
    triagem = painel["triagem_prioritaria"]
    assert triagem["qtd_bloqueios_fiscais"] == painel["bloqueios_fiscais"]
    assert triagem["qtd_campos_a_conferir"] == painel["campos_pendentes"]
    assert triagem["qtd_divergencias_integridade"] == painel["bloqueios_estruturais"]
    assert triagem["qtd_bloqueios_cde_apos_correcoes"] == painel["auditoria_cde"]["bloqueios_remanescentes"]
    assert not triagem["apto_pva"] and not triagem["apto_transmitir"]
    assert "TRIAGEM PRIORITARIA EFD" in formatar_triagem_prioritaria_efd(triagem)


def test_avisos_repetidos_sao_agrupados_sem_somar_guias():
    previa = {"cnpj": "68119724000273", "competencia": "11/2026", "uf": "SP",
              "resumo": {"nfe_referenciadas_fora_lote": ["a", "b"],
                         "transportes_cte": {"qtd_ctes": 9,
                            "nfes_sem_cte_correspondente_no_lote": ["c"]}}}
    modelo = {"cnpj": previa["cnpj"], "competencia": previa["competencia"], "uf": "SP",
              "bloqueios_fiscais": 3, "bloqueios_estruturais": 0,
              "campos_pendentes": 2,
              "pendencias_campos": {"D190.VL_ICMS": 2},
              "pendencias_estruturais": [],
              "auditoria_cde": {"bloqueios_remanescentes": 2,
                               "correcoes_aplicadas_memoria": 0,
                               "detalhes_correcoes_bloqueadas": []},
              "pendencias_fiscais": [
                  {"codigo": "CTE_SEM_DATA", "registro": "D100",
                   "mensagem": "Data a conferir", "proxima_acao": "Comprovar data"},
                  {"codigo": "CTE_SEM_DATA", "registro": "D100",
                   "mensagem": "Data a conferir", "proxima_acao": "Comprovar data"},
                  {"codigo": "PVA_PENDENTE", "registro": "Geral",
                   "mensagem": "PVA", "proxima_acao": "Validar"},
              ]}
    r = triagem_prioritaria_efd(previa, modelo)
    assert r["grupos"]["DOCUMENTOS_E_CONCILIACAO"][0]["ocorrencias"] == 2
    assert r["qtd_bloqueios_fiscais"] == 3
    assert r["referencias_nfe_fora_lote"] == 2
    assert r["nfe_sem_cte_no_lote"] == 1
    assert "nao representam" in r["alerta"]


def test_triagem_rejeita_outro_estabelecimento(tmp_path: Path):
    previa = _preparar(tmp_path)
    painel = consolidar_bloqueios_sped_xml(previa)
    painel["competencia"] = "10/2026"
    with pytest.raises(ValueError, match="outro CNPJ"):
        triagem_prioritaria_efd(previa, painel)
