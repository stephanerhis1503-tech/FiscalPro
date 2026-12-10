"""Testes da nova Conciliação Contábil do SPED Inteligente (somente leitura)."""
from pathlib import Path
from decimal import Decimal

import pytest
from openpyxl import Workbook, load_workbook

from src.sped.conciliacao_contabil import ErroConciliacao, conciliar_arquivos


CNPJ = "12345678000195"


def _registro(codigo, campos):
    return "|" + codigo + "|" + "|".join(str(x) for x in campos) + "|\n"


def _montar(tmp_path: Path, *, cnpj_f=CNPJ, cnpj_c=CNPJ, mes_f="01", mes_c="01",
            valor_f="100,00", valor_c="100,00", valor_b=100.00, numero="123",
            chave="35112612345678000195550010000001231000000123",
            servico=False, duplicar=False):
    fiscal = tmp_path / "fiscal.txt"
    contrib = tmp_path / "contrib.txt"
    contab = tmp_path / "escrituracao.xlsx"
    cab_f = ["019", "0", f"01{mes_f}2026", f"30{mes_f}2026",
             "EMPRESA TESTE", cnpj_f, "", "SP", "IE", "3550308"]
    # Substitui a data de fim por uma data válida, exceto se o teste usar apenas mês 01.
    cab_f[3] = "31012026" if mes_f == "01" else "30112026"
    cab_c = ["006", "0", "0", "", f"01{mes_c}2026",
             "31012026" if mes_c == "01" else "30112026",
             "EMPRESA TESTE", cnpj_c, "SP"]
    c100 = ["0", "1", "P001", "55", "00", "1", numero, chave,
            "15012026", "15012026", valor_f, "0", "0", "0", "100,00", "0",
            "0", "0", "0", "100,00", "12,00", "0", "0", "0", "1,65", "7,60"]
    c100_c = c100[:]
    c100_c[10] = valor_c
    registros_f = [_registro("0000", cab_f), _registro("C100", c100)]
    registros_c = [_registro("0000", cab_c), _registro("C100", c100_c)]
    if duplicar:
        registros_f.append(_registro("C100", c100))
    if servico:
        a100 = ["0", "1", "P001", "00", "1", "", "456", "", "15012026",
                "15012026", "40,00", "0", "0", "40,00", "0,66", "40,00", "3,04"]
        registros_c.append(_registro("A100", a100))
    fiscal.write_text("".join(registros_f), encoding="utf-8")
    contrib.write_text("".join(registros_c), encoding="utf-8")
    livro = Workbook()
    aba = livro.active
    aba.title = "Escrituração"
    aba.append(["Número da nota", "Série", "Modelo", "Operação", "Chave de acesso",
                "Valor total", "ICMS", "PIS", "COFINS", "CNPJ Empresa"])
    aba.append([int(numero), "1", "55", "Entrada", chave, valor_b, 12, 1.65, 7.6, cnpj_f])
    if servico:
        aba.append([456, "1", "Serviço", "Entrada", "", 40, None, 0.66, 3.04, cnpj_f])
    livro.save(contab)
    return fiscal, contrib, contab


def test_conciliacao_confere_tres_fontes_e_exporta_excel(tmp_path):
    arquivos = _montar(tmp_path)
    resultado = conciliar_arquivos(*arquivos)
    assert resultado.cnpj == CNPJ
    assert resultado.competencia == "01/2026"
    assert resultado.conciliados == 1
    assert resultado.divergencias == 0
    assert resultado.revisar == 0
    saida = resultado.salvar_excel(tmp_path / "resultado.xlsx")
    livro = load_workbook(saida, read_only=True, data_only=True)
    assert livro.sheetnames == ["Resumo", "Conciliação", "Pendências"]
    assert livro["Conciliação"]["A2"].value == "CONCILIADO"
    assert livro["Conciliação"]["I2"].value == 100
    livro.close()


def test_divergencia_na_contabilidade_e_arquivo_preservado(tmp_path):
    arquivos = _montar(tmp_path, valor_b=112.30)
    antes = [p.read_bytes() for p in arquivos]
    resultado = conciliar_arquivos(*arquivos)
    assert resultado.divergencias == 1
    assert resultado.linhas[0].diferenca("fiscal", "contabilidade") == Decimal("-12.30")
    assert "Fiscal × Contabilidade" in resultado.linhas[0].detalhes
    assert antes == [p.read_bytes() for p in arquivos]


def test_bloqueia_cnpj_ou_competencia_divergentes(tmp_path):
    arquivos = _montar(tmp_path, cnpj_c="99999999000191")
    with pytest.raises(ErroConciliacao, match="CNPJ diferente"):
        conciliar_arquivos(*arquivos)
    arquivos = _montar(tmp_path, mes_c="11")
    with pytest.raises(ErroConciliacao, match="Competência diferente"):
        conciliar_arquivos(*arquivos)


def test_servico_a100_nao_gera_falta_obrigatoria_no_fiscal(tmp_path):
    arquivos = _montar(tmp_path, servico=True)
    resultado = conciliar_arquivos(*arquivos)
    assert resultado.conciliados == 2
    servicos = [l for l in resultado.linhas if l.documento.numero == "456"]
    assert len(servicos) == 1
    assert servicos[0].situacao == "CONCILIADO"
    assert servicos[0].fiscal is None


def test_documento_duplicado_e_marcado_revisar(tmp_path):
    arquivos = _montar(tmp_path, duplicar=True)
    resultado = conciliar_arquivos(*arquivos)
    assert resultado.revisar == 1
    assert resultado.linhas[0].repetidos


def test_relatorio_sem_identificador_e_valor_e_recusado(tmp_path):
    arquivos = _montar(tmp_path)
    livro = Workbook()
    livro.active.append(["Conta", "Débito", "Crédito"])
    livro.save(arquivos[2])
    with pytest.raises(ErroConciliacao, match="Não encontrei colunas"):
        conciliar_arquivos(*arquivos)


def test_ui_registra_nova_aba_e_comandos():
    fonte = Path("src/ui/janela_sped_inteligente.py").read_text(encoding="utf-8")
    assert 'text="Conciliação Contábil"' in fonte
    assert "command=self._executar_conciliacao_contabil" in fonte
    assert "command=self._salvar_conciliacao_pdf" in fonte
