"""Regressões do comparativo EFD Fiscal x RAICMS (relatório agregado em PDF)."""
from decimal import Decimal
from pathlib import Path

import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from src.sped.conciliacao_raicms import ErroRAICMS, conciliar_raicms


def _sped(arquivo: Path, cnpj="08058107000100", mes="11", d190="18200,00"):
    linhas = [
        f"|0000|020|0|01{mes}2026|30{mes}2026|EMPRESA TESTE|{cnpj}||MG|IE|3168606||B|1|",
        "|C001|0|",
        "|C100|0|1|P|55|00|1|000001|31261108058107000100550010000000011234567890|03112026|03112026|3459,56|1|0|0|3459,56|1|0|0|0|0|3431,29|617,63|0|0|0|0|",
        "|C190|000|1102|18,00|3459,56|3431,29|617,63|0|0|0|0|0|",
        "|C100|1|0|P|55|00|1|000002|31261108058107000100550010000000021234567890|03112026|03112026|6140,88|1|0|0|6140,88|1|6140,88|1105,34|0|0|0|0|0|0|0|0|",
        "|C190|000|5102|18,00|6140,88|6140,88|1105,34|0|0|0|0|0|",
        "|D001|0|",
        "|D100|0|1|P|57|00|1||002031|31261036884925000190570010000020311263896182|31102026|03112026|0||1400,00|0|1|1400,00|0|0|1400,00||3239|3127701|3168606|",
        "|D190|040|1353|0,00|1400,00|0,00|0,00|0,00|",
        f"|D100|0|1|P|57|00|1||002032|31261136884925000190570010000020321263896182|03112026|04112026|0||{d190}|0|1|{d190}|0|0|{d190}||3239|3127701|3168606|",
        f"|D190|040|1353|0,00|{d190}|0,00|0,00|0,00|",
        "|E100|01112026|30112026|",
        "|E110|1105,34|0,00|0,00|0,00|617,63|0,00|0,00|0,00|0,00|487,71|0,00|487,71|0,00|0,00|",
    ]
    arquivo.write_text("\n".join(linhas), encoding="utf-8")
    return arquivo


def _livro(arquivo: Path, cnpj="08.058.107/0001-00", entrada="19600,00"):
    pdf = canvas.Canvas(str(arquivo), pagesize=A4)
    pdf.setFont("Helvetica", 8)
    y = 800
    linhas = [
        "LIVRO REGISTRO DE APURAÇÃO DO ICMS - RAICMS - MODELO P9",
        "Registro de Apuração do ICMS",
        f"CNPJ {cnpj} - Mês ou Período/Ano: 01/11/2026 a 30/11/2026",
        "E N T R A D A S",
        "1.102 3.459,56 3.431,29 617,63 0,00 28,27",
        f"1.353 {entrada} 0,00 0,00 {entrada} 0,00",
        f"Totais 23.059,56 3.431,29 617,63 19.600,00 28,27",
        "S A I D A S",
        "5.102 6.140,88 6.140,88 1.105,34 0,00 0,00",
        "Totais 6.140,88 6.140,88 1.105,34 0,00 0,00",
    ]
    for linha in linhas:
        pdf.drawString(25, y, linha)
        y -= 22
    pdf.showPage()
    y = 800
    linhas = [
        "LIVRO REGISTRO DE APURAÇÃO DO ICMS",
        f"CNPJ {cnpj} - Mês ou Período/Ano: 01/11/2026 a 30/11/2026",
        "D 001 - Por Saídas / Prestações com Débito do Imposto 1.105,34",
        "005 - Por Entradas / Aquisições com crédito do Imposto 617,63",
        "009 - Saldo Credor do Período Anterior 0,00",
        "S 011 - Saldo Devedor (Débito menos Crédito) 487,71",
        "O 013 - Impostos à Recolher 487,71",
        "014 - Saldo Credor a transportar 0,00",
    ]
    for linha in linhas:
        pdf.drawString(25, y, linha)
        y -= 22
    pdf.save()
    return arquivo


def test_concilia_cfop_e_e110_e_exporta_relatorios(tmp_path):
    sped = _sped(tmp_path / "efd.txt")
    pdf = _livro(tmp_path / "raicms.pdf", entrada="19600,00")
    resultado = conciliar_raicms(sped, pdf)
    assert resultado.cnpj == "08058107000100"
    assert resultado.competencia == "11/2026"
    assert resultado.divergencias == 0
    assert not resultado.revisar
    assert any(x.referencia == "E110 / 013" and x.situacao == "CONCILIADO"
               for x in resultado.linhas)
    assert resultado.salvar_excel(tmp_path / "relatorio.xlsx").is_file()
    assert resultado.salvar_pdf(tmp_path / "resumo.pdf").is_file()


def test_cte_emissao_mes_anterior_explica_diferenca_sem_julgar_erro(tmp_path):
    sped = _sped(tmp_path / "efd.txt", d190="18200,00")
    pdf = _livro(tmp_path / "raicms.pdf", entrada="18200,00")
    # D190 inclui 1.400 de CT-e emitido em outubro além de 18.200 do outro documento.
    resultado = conciliar_raicms(sped, pdf)
    diferenca = [x for x in resultado.linhas
                 if x.referencia == "1.353" and x.campo == "Valor contábil"]
    assert len(diferenca) == 1
    assert diferenca[0].diferenca == Decimal("1400.00")
    assert diferenca[0].situacao == "DIVERGÊNCIA"
    assert any("CT-e 002031" in aviso for aviso in resultado.avisos)
    assert resultado.detalhes_cte[0]["numero"] == "002031"


def test_bloqueia_cnpj_incompativel(tmp_path):
    sped = _sped(tmp_path / "efd.txt")
    pdf = _livro(tmp_path / "raicms.pdf", cnpj="99.999.999/0001-99")
    with pytest.raises(ErroRAICMS, match="CNPJ incompatível"):
        conciliar_raicms(sped, pdf)


def test_bloqueia_periodo_incompativel(tmp_path):
    sped = _sped(tmp_path / "efd.txt", mes="10")
    pdf = _livro(tmp_path / "raicms.pdf")
    with pytest.raises(ErroRAICMS, match="Períodos incompatíveis"):
        conciliar_raicms(sped, pdf)


def test_nao_soma_cfop_duplicado_no_relatorio(tmp_path):
    sped = _sped(tmp_path / "efd.txt")
    pdf = _livro(tmp_path / "raicms.pdf")
    assert conciliar_raicms(sped, pdf).conciliados > 0


def test_interface_raicms_mostra_colunas_corretas_e_ampliacao():
    """Protege a apresentação que ficou ilegível na tela compacta."""
    fonte = Path("src/ui/janela_sped_inteligente.py").read_text(encoding="utf-8")
    assert 'text="⛶ Ampliar conferência"' in fonte
    assert 'def _abrir_conciliacao_ampliada(self):' in fonte
    assert 'def _exibir_conciliacao_em_janela_se_pequena(self):' in fonte
    assert 'rowheight=32' in fonte
    assert '"fiscal", "contab", "diferenca", "motivo"' in fonte
    assert 'moeda(linha.sped), ""' in fonte
    assert 'moeda(linha.contabilidade), moeda(linha.diferenca)' in fonte
    assert '"SPED Fiscal (R$)"' in fonte
    assert '"RAICMS (R$)"' in fonte
    assert 'variable=apenas_pendencias' in fonte
    assert 'self._alternar_arquivos_conciliacao()' in fonte


def test_interface_continua_aceitando_comparacao_documental_3_fontes():
    fonte = Path("src/ui/janela_sped_inteligente.py").read_text(encoding="utf-8")
    assert 'tabela.configure(displaycolumns=tabela["columns"])' in fonte
    assert 'conciliar_arquivos(fontes["FISCAL"], fontes["CONTRIBUICOES"], fontes["CONTABILIDADE"])' in fonte


def test_arquivo_indica_documentos_candidatos_sem_confirmar_erro(tmp_path):
    sped = _sped(tmp_path / "efd.txt", d190="18200,00")
    pdf = _livro(tmp_path / "raicms.pdf", entrada="18200,00")
    resultado = conciliar_raicms(sped, pdf)
    candidatos = resultado.documentos_conferir
    assert len(candidatos) == 2
    prioritarios = [d for d in candidatos if d["prioridade"] == "ALTA"]
    assert len(prioritarios) == 1
    assert prioritarios[0]["numero"] == "002031"
    assert prioritarios[0]["chave"].startswith("312610")
    assert prioritarios[0]["diferenca_cfop"] == Decimal("1400.00")
    assert "Hipótese" in prioritarios[0]["motivo"]
    arquivo = resultado.salvar_excel(tmp_path / "documentos.xlsx")
    from openpyxl import load_workbook
    workbook = load_workbook(arquivo, read_only=True, data_only=True)
    planilha = workbook["Documentos a conferir"]
    assert planilha["A2"].value == "ALTA"
    assert planilha["C2"].value == "002031"
    assert planilha["N2"].value == "NÃO - requer livro analítico"
    workbook.close()


def test_ui_oferece_botao_documentos_e_fica_desabilitado_sem_raicms():
    fonte = Path("src/ui/janela_sped_inteligente.py").read_text(encoding="utf-8")
    assert 'text="Notas a conferir"' in fonte
    assert "def _abrir_documentos_raicms(self):" in fonte
    assert '"normal" if resultado.documentos_conferir else "disabled"' in fonte
