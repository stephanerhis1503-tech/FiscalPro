"""Inicializador isolado do gerador SPED XML para teste no Windows.

NAO importa main.py nem abre bancos/cadastros do FiscalPro principal.
O perfil de teste usa pasta LOCALAPPDATA separada; nenhuma credencial ou
base principal e copiada, migrada ou modificada.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


def preparar_perfil_isolado() -> Path:
    origem = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    perfil = origem / "FiscalPro_SPED_Teste" / "perfil_isolado"
    perfil.mkdir(parents=True, exist_ok=True)
    os.environ["LOCALAPPDATA"] = str(perfil)
    return perfil


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] not in {"--smoke"}:
        print("Uso: FiscalPro_SPED_Teste.exe [--smoke]")
        return 2
    preparar_perfil_isolado()
    from tools.abrir_gerador_sped_xml_teste import verificar_dependencias, abrir_tela
    verificar_dependencias()
    if len(sys.argv) > 1 and sys.argv[1] == "--smoke":
        print("OK: motor SPED XML carregado no perfil isolado; banco principal nao aberto.")
        return 0
    abrir_tela()
    return 0


if __name__ == "__main__":
    sys.exit(main())
