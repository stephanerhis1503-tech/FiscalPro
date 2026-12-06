"""Abrir apenas o gerador de SPED por XML em modo de teste isolado.

Nao importa main.py, nao abre login, nao prepara bancos de dados, certificados,
backup ou empresas locais. So processa XML/ZIP selecionados pela pessoa.
Nao gera SPED TXT e nao transmite EFD.
"""
from __future__ import annotations

import sys
from pathlib import Path

RAIZ_REPOSITORIO = Path(__file__).resolve().parents[1]
if str(RAIZ_REPOSITORIO) not in sys.path:
    sys.path.insert(0, str(RAIZ_REPOSITORIO))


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
    if len(sys.argv) > 1 and sys.argv[1] == "--smoke":
        verificar_dependencias()
        print("OK: Gerador SPED XML importado. Nenhum banco ou arquivo do usuario acessado.")
        return 0
    if len(sys.argv) > 1:
        print("Uso: python tools/abrir_gerador_sped_xml_teste.py [--smoke]")
        return 2
    verificar_dependencias()
    abrir_tela()
    return 0


if __name__ == "__main__":
    sys.exit(main())
