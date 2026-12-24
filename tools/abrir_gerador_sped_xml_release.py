"""Inicializador isolado do gerador SPED XML para teste no Windows.

Nao importa main.py nem abre bancos/cadastros do FiscalPro principal.
O perfil de teste usa pasta LOCALAPPDATA separada, sem copiar ou migrar
dados existentes da aplicacao principal.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

RAIZ_REPOSITORIO = Path(__file__).resolve().parents[1]
if str(RAIZ_REPOSITORIO) not in sys.path:
    sys.path.insert(0, str(RAIZ_REPOSITORIO))


def preparar_perfil_isolado() -> Path:
    origem = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    perfil = origem / "FiscalPro_SPED_Teste" / "perfil_isolado"
    perfil.mkdir(parents=True, exist_ok=True)
    os.environ["LOCALAPPDATA"] = str(perfil)
    return perfil


def verificar_dependencias() -> None:
    from src.sped.gerador_xml_inventario import inventariar_xmls
    from src.sped.gerador_xml_previa import montar_previa_sped_xml
    from src.sped.gerador_xml_cadastro import CadastroEFDPreliminar
    from src.ui.janela_gerador_sped_xml import JanelaGeradorSPEDXML
    assert callable(inventariar_xmls)
    assert callable(montar_previa_sped_xml)
    assert callable(CadastroEFDPreliminar.carregar_json)
    assert JanelaGeradorSPEDXML.__name__ == "JanelaGeradorSPEDXML"


def abrir_tela() -> None:
    import tkinter as tk
    from src.ui.estilos import configurar_tema
    from src.ui.janela_gerador_sped_xml import JanelaGeradorSPEDXML
    root = tk.Tk()
    root.withdraw()
    configurar_tema(root)
    tela = JanelaGeradorSPEDXML(root)

    def fechar() -> None:
        root.destroy()

    tela.protocol("WM_DELETE_WINDOW", fechar)
    tela.focus_force()
    root.mainloop()


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] not in {"--smoke"}:
        print("Uso: FiscalPro_SPED_Teste.exe [--smoke]")
        return 2
    preparar_perfil_isolado()
    verificar_dependencias()
    if len(sys.argv) > 1 and sys.argv[1] == "--smoke":
        print("OK: motor SPED XML no perfil isolado; banco principal nao aberto.")
        return 0
    abrir_tela()
    return 0


if __name__ == "__main__":
    sys.exit(main())
