"""Testa que o launcher SPED nao usa a pasta de dados do FiscalPro principal."""
from __future__ import annotations
import os
from pathlib import Path

from tools.abrir_gerador_sped_xml_release import preparar_perfil_isolado
from src.sped.gerador_xml_autosessao import pasta_progresso


def test_perfil_sped_isolado_sem_alterar_banco_principal(tmp_path, monkeypatch):
    principal = tmp_path / "FiscalPro"
    principal.mkdir()
    banco = principal / "dados" / "financeiro" / "contas_pagar.db"
    banco.parent.mkdir(parents=True)
    banco.write_bytes(b"DADOS ORIGINAIS NAO MODIFICAR")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    destino = preparar_perfil_isolado()
    assert destino == tmp_path / "FiscalPro_SPED_Teste" / "perfil_isolado"
    assert os.environ["LOCALAPPDATA"] == str(destino)
    assert pasta_progresso() == destino / "FiscalPro" / "GeradorSPED"
    assert banco.read_bytes() == b"DADOS ORIGINAIS NAO MODIFICAR"


def test_launcher_nao_importa_main_principal():
    texto = (Path(__file__).resolve().parents[1]
             / "tools" / "abrir_gerador_sped_xml_release.py").read_text(encoding="utf-8")
    assert "def verificar_dependencias()" in texto
    assert "def abrir_tela()" in texto
    assert "import main" not in texto
    assert "contas_pagar.db" not in texto
