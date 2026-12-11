"""Regressão: abas descontinuadas não reaparecem na PR30.

A remoção é apenas visual; a base financeira não deve ser apagada,
migrada automaticamente para vazio nem sobrescrita pelo instalador.
"""
import ast
from pathlib import Path

ARQUIVO = Path("src/ui/janela_principal.py")


def _funcao_da_classe(nome):
    arvore = ast.parse(ARQUIVO.read_text(encoding="utf-8"))
    classe = next(
        item for item in arvore.body
        if isinstance(item, ast.ClassDef) and item.name == "JanelaPrincipal"
    )
    return next(
        item for item in classe.body
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
        and item.name == nome
    )


def test_abas_legadas_nao_sao_registradas_ou_montadas():
    funcao = _funcao_da_classe("criar_abas")
    chamadas = []
    for no in ast.walk(funcao):
        if not isinstance(no, ast.Call) or not isinstance(no.func, ast.Attribute):
            continue
        chamadas.append(ast.unparse(no))
    declaracao = "\n".join(chamadas)
    for nome in ("aba_correcoes", "aba_relatorios", "aba_entregas"):
        assert f"self.notebook.add(self.{nome}," not in declaracao
    for nome in ("criar_painel_correcoes", "criar_painel_relatorios",
                 "criar_painel_entregas"):
        assert f"self.{nome}()" not in declaracao
    for nome in ("aba_sped", "aba_empresas", "aba_tributacao", "aba_dere",
                 "aba_financeiro", "aba_nfse"):
        assert f"self.notebook.add(self.{nome}," in declaracao
    assert "self.criar_painel_financeiro()" in declaracao


def test_atualizacao_de_empresas_nao_exige_painel_que_foi_removido():
    funcao = _funcao_da_classe("_empresas_atualizadas")
    assert "hasattr(self, 'painel_entregas')" in ast.unparse(funcao)


def test_banco_e_backup_continuam_separados_do_instalador():
    caminhos = Path("src/core/caminhos.py").read_text(encoding="utf-8")
    script = Path("instalador/FiscalPro.iss").read_text(encoding="utf-8")
    assert '"contas_pagar.db"' in caminhos
    assert '"financeiro"' in caminhos
    assert '%LOCALAPPDATA%' not in script or "FiscalPro" in script
    assert 'Source: "..\\dist\\FiscalPro\\*"' in script
    assert 'DestDir: "{app}"' in script
    assert 'DestDir: "{localappdata}\\FiscalPro' not in script
