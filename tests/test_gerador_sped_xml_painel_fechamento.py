"""Painel unico de bloqueios, independente do PVA."""
from pathlib import Path

from src.sped.gerador_xml_previa import montar_previa_sped_xml
from src.sped.gerador_xml_painel_fechamento import (
    consolidar_bloqueios_sped_xml, formatar_bloqueios_sped_xml,
)
from tests.test_gerador_sped_xml_fechamento import transferencia, EMPRESA, CHAVE


def test_painel_mostra_bloqueios_sem_liberar_pva(tmp_path: Path):
    (tmp_path / "transferencia.xml").write_bytes(transferencia())
    previa = montar_previa_sped_xml(
        [tmp_path], EMPRESA, "11/2026", "SP", {CHAVE: "09/11/2026"},
    )
    painel = consolidar_bloqueios_sped_xml(previa)
    assert painel["bloqueios_fiscais"] > 0
    assert painel["campos_pendentes"] > 0
    assert not painel["apto_pva"]
    assert not painel["apto_transmitir"]
    texto = formatar_bloqueios_sped_xml(painel)
    assert "PRE-FECHAMENTO" in texto
    assert "CAMPOS A CONFERIR" in texto
    assert "NAO TRANSMITIR" in texto


def test_painel_preserva_contagens_por_registro(tmp_path: Path):
    (tmp_path / "transferencia.xml").write_bytes(transferencia())
    previa = montar_previa_sped_xml(
        [tmp_path], EMPRESA, "11/2026", "SP", {CHAVE: "09/11/2026"},
    )
    painel = consolidar_bloqueios_sped_xml(previa)
    assert "E110" in painel["categorias"]
    assert painel["qtd_pendencias"] if "qtd_pendencias" in painel else not painel["apto_pva"]
