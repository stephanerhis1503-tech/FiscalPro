"""Conciliação do RAICMS da contabilidade (PDF) com EFD ICMS/IPI.

Módulo SOMENTE LEITURA, comparativo por CFOP + apuração E110.
RAICMS é relatório agregado; não é escrituração documental/razão analítico.
Não confronta PIS/COFINS com RAICMS nem infere crédito ou dívida tributária.
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .leitor import LeitorSPEDUnificado

CENTAVO = Decimal("0.01")
MOEDA_RE = r"-?\d[\d.]*,\d{2}"
CAMPOS = ("Valor contábil", "Base ICMS", "ICMS")
MAPA_APURACAO = {
    "001": ("Débitos por saídas", 2),
    "005": ("Créditos por entradas", 6),
    "009": ("Saldo credor anterior", 10),
    "011": ("Saldo devedor apurado", 11),
    "013": ("ICMS a recolher", 13),
    "014": ("Saldo credor a transportar", 14),
}


class ErroRAICMS(ValueError):
    """Impossibilidade de conferir, sem presumir, os dados da escrituração."""


def _dinheiro(valor: str | None, *, campo: str = "") -> Decimal:
    texto = (valor or "").strip()
    if not texto:
        raise ErroRAICMS(f"Valor ausente: {campo}")
    texto = texto.replace(".", "").replace(",", ".")
    try:
        return Decimal(texto).quantize(CENTAVO)
    except InvalidOperation as erro:
        raise ErroRAICMS(f"Valor inválido em {campo}: {valor!r}") from erro


def _fiscal_moeda(valor: str | None) -> Decimal:
    if not valor:
        return Decimal("0.00")
    return _dinheiro(valor, campo="SPED")


def _moeda(valor: Decimal) -> str:
    return f"{valor:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _validar_data(valor: str) -> date:
    try:
        return datetime.strptime(valor, "%d%m%Y").date()
    except ValueError as erro:
        raise ErroRAICMS(f"Data inválida no SPED: {valor!r}") from erro


def _normalizar_cfop(cfop: str) -> str:
    return re.sub(r"\D", "", cfop)


@dataclass(frozen=True)
class LinhaComparacaoRAICMS:
    grupo: str
    referencia: str
    campo: str
    sped: Decimal | None
    contabilidade: Decimal | None
    situacao: str
    detalhes: str = ""

    @property
    def diferenca(self) -> Decimal | None:
        if self.sped is None or self.contabilidade is None:
            return None
        return self.sped - self.contabilidade


@dataclass
class ResultadoRAICMS:
    cnpj: str
    competencia: str
    linhas: list[LinhaComparacaoRAICMS]
    avisos: list[str]
    arquivo_fiscal: str
    arquivo_pdf: str
    detalhes_cte: list[dict]
    documentos_conferir: list[dict] = field(default_factory=list)

    @property
    def conciliados(self) -> int:
        return sum(l.situacao == "CONCILIADO" for l in self.linhas)

    @property
    def divergencias(self) -> int:
        return sum(l.situacao == "DIVERGÊNCIA" for l in self.linhas)

    @property
    def revisar(self) -> int:
        return sum(l.situacao == "REVISAR" for l in self.linhas)

    def salvar_excel(self, caminho: str | Path) -> Path:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter

        arquivo = Path(caminho)
        livro = Workbook()
        resumo = livro.active
        resumo.title = "Resumo"
        resumo.append(["FISCALPRO | EFD FISCAL X RAICMS DA CONTABILIDADE"])
        resumo.append(["CNPJ", self.cnpj])
        resumo.append(["Competência", self.competencia])
        resumo.append(["Tipo de conferência", "Por CFOP e apuração E110 (PDF agregado)"])
        resumo.append(["Situação", "Somente leitura; não transmitir"])
        resumo.append([])
        resumo.append(["Indicador", "Quantidade"])
        resumo.append(["Conciliados", self.conciliados])
        resumo.append(["Divergências", self.divergencias])
        resumo.append(["Revisar", self.revisar])
        resumo.append(["Documentos relacionados aos CFOPs divergentes", len(self.documentos_conferir)])
        resumo.append(["Prioridade alta", sum(d["prioridade"] == "ALTA" for d in self.documentos_conferir)])
        resumo.append([])
        resumo.append(["Observações e limitações"])
        for aviso in self.avisos:
            resumo.append([aviso])

        cabecalhos = ["Grupo", "CFOP / apuração", "Campo", "SPED Fiscal (R$)",
                      "Contabilidade / RAICMS (R$)", "Diferença SPED - RAICMS (R$)",
                      "Situação", "Motivo / observação"]
        abas = (
            ("CFOP", [l for l in self.linhas if l.grupo == "CFOP"]),
            ("Apuração E110", [l for l in self.linhas if l.grupo == "APURACAO"]),
            ("Totais", [l for l in self.linhas if l.grupo == "TOTAL"]),
            ("Divergências", [l for l in self.linhas if l.situacao != "CONCILIADO"]),
        )
        for titulo, linhas in abas:
            aba = livro.create_sheet(titulo)
            aba.append(cabecalhos)
            for l in linhas:
                nr = aba.max_row + 1
                aba.append([
                    l.grupo, l.referencia, l.campo,
                    float(l.sped) if l.sped is not None else None,
                    float(l.contabilidade) if l.contabilidade is not None else None,
                    f"=D{nr}-E{nr}" if l.diferenca is not None else None,
                    l.situacao, l.detalhes,
                ])
            aba.freeze_panes = "D2"
            aba.auto_filter.ref = f"A1:H{aba.max_row}"
            for linha in aba.iter_rows(min_row=2):
                cor = ("FBE5E3" if linha[6].value == "DIVERGÊNCIA"
                       else "FFF2D8" if linha[6].value == "REVISAR" else "ECF6F1")
                for celula in linha:
                    celula.fill = PatternFill("solid", fgColor=cor)
                for j in (3, 4, 5):
                    linha[j].number_format = '#,##0.00;[Red](#,##0.00);"-"'
        # A planilha da contabilidade está agregada por CFOP. A seleção documental
        # relaciona candidatos, mas não confirma uma nota a corrigir.
        aba_documentos = livro.create_sheet("Documentos a conferir", 1)
        aba_documentos.append([
            "Prioridade", "Documento", "Número", "Série", "Chave", "CFOP",
            "Emissão", "Entrada / prestação", "Valor CFOP (R$)",
            "Diferença no CFOP (R$)", "Linha SPED", "Motivo / hipótese",
            "Ação sugerida", "Correção confirmada?",
        ])
        for doc in self.documentos_conferir:
            aba_documentos.append([
                doc["prioridade"], doc["tipo"], doc["numero"], doc["serie"],
                doc["chave"], doc["cfop"], doc["emissao"], doc["entrada"],
                float(doc["valor"]), float(doc["diferenca_cfop"]), doc["linha"],
                doc["motivo"], doc["acao"], "NÃO - requer livro analítico",
            ])
        aba_documentos.freeze_panes = "G2"
        aba_documentos.auto_filter.ref = f"A1:N{aba_documentos.max_row}"
        for linha in aba_documentos.iter_rows(min_row=2):
            cor = "FFF0D9" if linha[0].value == "ALTA" else "EEF3F8"
            for celula in linha:
                celula.fill = PatternFill("solid", fgColor=cor)
            for indice in (8, 9):
                linha[indice].number_format = '#,##0.00;[Red](#,##0.00);"-"'

        aba_cte = livro.create_sheet("CT-e para conferir")
        aba_cte.append(["CT-e", "Emissão", "Data entrada/prestação", "CFOP", "Valor (R$)",
                        "Linha D100", "Observação"])
        for detalhe in self.detalhes_cte:
            aba_cte.append([
                detalhe["numero"], detalhe["emissao"], detalhe["entrada"],
                detalhe["cfop"], float(detalhe["valor"]), detalhe["linha"],
                detalhe["observacao"],
            ])
        aba_cte.freeze_panes = "A2"
        aba_cte.auto_filter.ref = f"A1:G{aba_cte.max_row}"
        for linha in aba_cte.iter_rows(min_row=2):
            linha[4].number_format = '#,##0.00;[Red](#,##0.00);"-"'

        for aba in livro:
            aba.sheet_view.showGridLines = False
            aba.row_dimensions[1].height = 27
            for celula in aba[1]:
                celula.fill = PatternFill("solid", fgColor="174A73")
                celula.font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
                celula.alignment = Alignment(vertical="center")
            if aba.title == "Resumo":
                aba.column_dimensions["A"].width = 82
                aba.column_dimensions["B"].width = 45
            elif aba.title == "Documentos a conferir":
                for i, largura in enumerate(
                    (15, 13, 15, 11, 49, 12, 18, 23, 23, 25, 16, 85, 80, 28), 1
                ):
                    aba.column_dimensions[get_column_letter(i)].width = largura
            elif aba.title == "CT-e para conferir":
                for i, width in enumerate((14, 17, 23, 11, 17, 13, 82), 1):
                    aba.column_dimensions[get_column_letter(i)].width = width
            else:
                for i, width in enumerate((17, 20, 31, 23, 28, 32, 16, 95), 1):
                    aba.column_dimensions[get_column_letter(i)].width = width
        livro.calculation.fullCalcOnLoad = True
        livro.save(arquivo)
        return arquivo

    def salvar_pdf(self, caminho: str | Path) -> Path:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
        from xml.sax.saxutils import escape

        caminho = Path(caminho)
        estilos = getSampleStyleSheet()
        pagina = SimpleDocTemplate(
            str(caminho), pagesize=landscape(A4), leftMargin=35, rightMargin=35,
            topMargin=26, bottomMargin=30,
        )
        elementos = []
        logo = Path(__file__).resolve().parents[2] / "assets" / "fiscalpro_logo_horizontal.png"
        if logo.exists():
            try:
                imagem = Image(str(logo))
                imagem.drawWidth = 125
                imagem.drawHeight = imagem.imageHeight / imagem.imageWidth * 125
                elementos.append(imagem)
            except Exception:
                pass
        elementos.append(Paragraph("CONCILIAÇÃO EFD FISCAL × RAICMS", estilos["Heading2"]))
        elementos.append(Paragraph(
            f"CNPJ {escape(self.cnpj)} · Competência {escape(self.competencia)} · "
            f"{self.conciliados} conferidos · {self.divergencias} divergentes · "
            f"{self.revisar} em revisão", estilos["Normal"],
        ))
        elementos.append(Spacer(1, 12))
        tabela_dados = [["Grupo", "CFOP / apuração", "Campo", "SPED", "RAICMS", "Dif. SPED - livro", "Situação"]]
        for l in self.linhas:
            tabela_dados.append([
                l.grupo, l.referencia[:32], l.campo,
                _moeda(l.sped) if l.sped is not None else "—",
                _moeda(l.contabilidade) if l.contabilidade is not None else "—",
                _moeda(l.diferenca) if l.diferenca is not None else "—", l.situacao,
            ])
        tabela = Table(
            tabela_dados, colWidths=[77, 137, 138, 98, 98, 117, 105], repeatRows=1,
            hAlign="LEFT",
        )
        tabela.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#174A73")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7),
            ("LEADING", (0, 0), (-1, -1), 9),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F4F7FA")]),
            ("LINEBELOW", (0, 1), (-1, -1), 0.35, colors.HexColor("#CCD5DB")),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        elementos.append(tabela)
        elementos.append(Spacer(1, 10))
        if self.documentos_conferir:
            elementos.append(Paragraph(
                "DOCUMENTOS LIGADOS AOS CFOPS DIVERGENTES - CONFERIR, NÃO CORRIGIR AUTOMATICAMENTE",
                estilos["Heading4"],
            ))
            elementos.append(Paragraph(
                "O RAICMS é consolidado por CFOP. As notas abaixo são candidatas para análise "
                "e não representam erros documentais confirmados.", estilos["Normal"],
            ))
            elementos.append(Spacer(1, 7))
            linhas_documentos = [["Prior.", "Tipo", "Número", "CFOP", "Emissão", "Entrada",
                                 "Valor CFOP", "Motivo"]]
            for doc in self.documentos_conferir[:30]:
                linhas_documentos.append([
                    doc["prioridade"], doc["tipo"], doc["numero"], doc["cfop"],
                    doc["emissao"], doc["entrada"], _moeda(doc["valor"]),
                    Paragraph(escape(doc["motivo"]), estilos["BodyText"]),
                ])
            tabela_documentos = Table(
                linhas_documentos, colWidths=[48, 48, 75, 52, 75, 75, 95, 302],
                repeatRows=1, hAlign="LEFT",
            )
            tabela_documentos.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#174A73")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1),
                 [colors.white, colors.HexColor("#F5F7FA")]),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
            ]))
            elementos.extend([Spacer(1, 8), tabela_documentos, Spacer(1, 12)])
        elementos.append(Paragraph("OBSERVAÇÕES IMPORTANTES", estilos["Heading4"]))
        for aviso in self.avisos[:14]:
            elementos.append(Paragraph("• " + escape(aviso), estilos["Normal"]))
            elementos.append(Spacer(1, 3))
        pagina.build(elementos)
        return caminho


def _linha(grupo: str, referencia: str, campo: str,
           sped: Decimal | None, contabil: Decimal | None, detalhes: str = "") -> LinhaComparacaoRAICMS:
    if sped is None or contabil is None:
        status = "REVISAR"
        detalhes = detalhes or "Campo sem correspondência; não presumir zero."
    elif abs(sped - contabil) >= CENTAVO:
        status = "DIVERGÊNCIA"
        detalhes = detalhes or "Diferença de valores; conferir critério do relatório e lançamentos."
    else:
        status = "CONCILIADO"
    return LinhaComparacaoRAICMS(grupo, referencia, campo, sped, contabil, status, detalhes)


def _abrir_raicms_pdf(caminho: Path):
    from pypdf import PdfReader
    try:
        paginas = [p.extract_text(extraction_mode="layout") or "" for p in PdfReader(str(caminho)).pages]
    except Exception as erro:
        raise ErroRAICMS(f"Não foi possível ler o PDF: {caminho.name}") from erro
    if not paginas or "REGISTRO DE APURAÇÃO DO ICMS" not in paginas[0].upper():
        raise ErroRAICMS("Este PDF não foi identificado como RAICMS textual. Use o livro de apuração do ICMS.")
    cabecalho = "\n".join(paginas[:2])
    identidade = re.search(r"CNPJ\s+(\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}|\d{14})", cabecalho, re.I)
    periodo = re.search(r"(\d{2}/\d{2}/\d{4})\s+a\s+(\d{2}/\d{2}/\d{4})", cabecalho, re.I)
    if not identidade or not periodo:
        raise ErroRAICMS("Não identifiquei CNPJ e período no cabeçalho do RAICMS.")
    cnpj = re.sub(r"\D", "", identidade.group(1))
    inicio = datetime.strptime(periodo.group(1), "%d/%m/%Y").date()
    fim = datetime.strptime(periodo.group(2), "%d/%m/%Y").date()
    if inicio > fim:
        raise ErroRAICMS("Período inválido no relatório RAICMS.")

    cfops: dict[str, tuple[Decimal, Decimal, Decimal, Decimal, Decimal]] = {}
    totais: dict[str, tuple[Decimal, Decimal, Decimal]] = {}
    secao = ""
    for linha in paginas[0].splitlines():
        upper = linha.upper()
        if re.search(r"\bE\s*N\s*T\s*R\s*A\s*D\s*A\s*S\b", upper):
            secao = "ENTRADAS"
        elif re.search(r"\bS\s*A\s*I\s*D\s*A\s*S\b", upper):
            secao = "SAIDAS"
        campos = linha.strip().split()
        if len(campos) == 6 and re.fullmatch(r"[1256]\.\d{3}", campos[0]):
            if all(re.fullmatch(MOEDA_RE, v) for v in campos[1:]):
                cfop = _normalizar_cfop(campos[0])
                if cfop in cfops:
                    raise ErroRAICMS(f"CFOP duplicado no RAICMS: {campos[0]}.")
                cfops[cfop] = tuple(_dinheiro(v, campo=cfop) for v in campos[1:])
        if linha.lstrip().startswith("Totais"):
            valores = re.findall(MOEDA_RE, linha)
            if secao and len(valores) == 5:
                if secao in totais:
                    raise ErroRAICMS(f"Total duplicado em {secao}.")
                valores_num = [_dinheiro(v, campo="Total RAICMS") for v in valores]
                totais[secao] = tuple(valores_num[:3])
    if not cfops or set(totais) != {"ENTRADAS", "SAIDAS"}:
        raise ErroRAICMS("Não consegui extrair a tabela de CFOPs e os totais do RAICMS.")

    apuracao: dict[str, Decimal] = {}
    for pagina in paginas[1:]:
        for linha in pagina.splitlines():
            match = re.search(r"^\s*[A-Z]?\s*(001|005|009|011|013|014)\s+-\s+.+?("+MOEDA_RE+r")\s*$", linha)
            if match:
                apuracao[match.group(1)] = _dinheiro(match.group(2), campo=match.group(1))
    if "001" not in apuracao or "005" not in apuracao or "013" not in apuracao:
        raise ErroRAICMS("Não consegui extrair os principais valores da apuração no RAICMS.")
    return cnpj, inicio, fim, cfops, totais, apuracao


def _ler_fiscal(caminho: Path):
    linhas, _ = LeitorSPEDUnificado().ler(caminho)
    identificacao = None
    e110 = None
    totais_cfop = defaultdict(lambda: [Decimal("0.00"), Decimal("0.00"), Decimal("0.00")])
    detalhes_cte = []
    documentos_cfop = []
    bloco = ""
    valido = False
    referencia = None
    for linha_num, reg, campos in LeitorSPEDUnificado.iterar_registros(linhas):
        if reg == "0000" and identificacao is None:
            identificacao = campos
        if reg == "E110":
            if e110 is not None:
                raise ErroRAICMS("Encontrados múltiplos E110; confira períodos/estabelecimentos no SPED.")
            e110 = campos
        if reg in ("C100", "D100"):
            bloco = reg[0]
            valido = campos[6] not in {"02", "03", "04", "05"}
            referencia = {
                "numero": campos[8] if reg == "C100" else campos[9],
                "serie": campos[7] if reg == "C100" else campos[8],
                "chave": campos[9] if reg == "C100" else campos[10],
                "tipo": "NF-e" if reg == "C100" else "CT-e",
                "emissao": campos[10] if reg == "C100" else campos[11],
                "entrada": campos[11] if reg == "C100" else campos[12],
                "linha": linha_num,
                "modelo": reg,
            }
        if reg not in ("C190", "D190") or bloco != reg[0] or not valido:
            continue
        if len(campos) <= 7:
            raise ErroRAICMS(f"{reg} incompleto na linha {linha_num}.")
        cfop = campos[3]
        if not re.fullmatch(r"\d{4}", cfop):
            raise ErroRAICMS(f"CFOP inválido no {reg}, linha {linha_num}.")
        valores = [_fiscal_moeda(campos[i]) for i in (5, 6, 7)]
        for i, valor in enumerate(valores):
            totais_cfop[cfop][i] += valor
        if referencia is not None:
            documentos_cfop.append({
                **referencia, "cfop": cfop, "valor": valores[0],
                "analitico": reg, "linha_analitico": linha_num,
            })
        if reg == "D190" and referencia is not None:
            detalhes_cte.append({
                "numero": referencia["numero"],
                "emissao": referencia["emissao"],
                "entrada": referencia["entrada"],
                "cfop": cfop,
                "valor": valores[0],
                "linha": referencia["linha"],
            })
    if not identificacao or not re.fullmatch(r"\d{8}", identificacao[4]):
        raise ErroRAICMS("O arquivo TXT informado não é EFD ICMS/IPI válido (0000).")
    if len(identificacao) <= 7 or len(re.sub(r"\D", "", identificacao[7])) != 14:
        raise ErroRAICMS("CNPJ ausente ou inválido no registro 0000 do SPED.")
    if e110 is None:
        raise ErroRAICMS("E110 ausente no SPED. Não é possível confrontar a apuração.")
    inicio = _validar_data(identificacao[4])
    fim = _validar_data(identificacao[5])
    if inicio > fim:
        raise ErroRAICMS("Período inválido no SPED.")
    return re.sub(r"\D", "", identificacao[7]), inicio, fim, totais_cfop, e110, detalhes_cte, documentos_cfop


def conciliar_raicms(arquivo_sped: str | Path, arquivo_pdf: str | Path) -> ResultadoRAICMS:
    """Compara EFD Fiscal (C190/D190 e E110) com RAICMS-P9 em PDF textual."""
    arquivo_sped, arquivo_pdf = Path(arquivo_sped), Path(arquivo_pdf)
    cnpj_sped, ini_sped, fim_sped, cfop_sped, e110, ctes, docs_fiscais = _ler_fiscal(arquivo_sped)
    cnpj_livro, ini_livro, fim_livro, cfop_livro, totais_livro, apuracao = _abrir_raicms_pdf(arquivo_pdf)
    if cnpj_sped != cnpj_livro:
        raise ErroRAICMS(
            f"CNPJ incompatível: SPED {cnpj_sped}, livro {cnpj_livro}. Nenhum dado foi conciliado."
        )
    if (ini_sped, fim_sped) != (ini_livro, fim_livro):
        raise ErroRAICMS(
            f"Períodos incompatíveis: SPED {ini_sped:%d/%m/%Y} a {fim_sped:%d/%m/%Y}, "
            f"RAICMS {ini_livro:%d/%m/%Y} a {fim_livro:%d/%m/%Y}."
        )

    linhas = []
    avisos = [
        "Livro RAICMS agregado por CFOP: não permite localizar notas ausentes individualmente.",
        "Colunas 'Isentas/Não tributadas' e 'Outras' dependem de enquadramento; não equiparar a valores do C190.",
        "C190/D190 são totalizados conforme escriturações válidas; conferir regime e lançamentos especiais.",
        "EFD-Contribuições não é comparável a este RAICMS para PIS/COFINS: requer seus relatórios próprios.",
    ]
    todos_cfops = sorted(set(cfop_sped) | set(cfop_livro))
    for cfop in todos_cfops:
        valores_sped = cfop_sped.get(cfop)
        valores_livro = cfop_livro.get(cfop)
        for i, campo in enumerate(CAMPOS):
            v_sped = valores_sped[i] if valores_sped is not None else None
            v_livro = valores_livro[i] if valores_livro is not None else None
            detalhes = ""
            if valores_sped is None:
                detalhes = "CFOP ausente nos registros C190/D190 do SPED."
            elif valores_livro is None:
                detalhes = "CFOP não apresentado no relatório RAICMS."
            linhas.append(_linha("CFOP", f"{cfop[0]}.{cfop[1:]}", campo,
                                v_sped, v_livro, detalhes))

    for titulo, prefixos in (("ENTRADAS", ("1", "2", "3")),
                              ("SAIDAS", ("5", "6", "7"))):
        valores_sped = [
            sum((valores[i] for cfop, valores in cfop_sped.items()
                 if cfop.startswith(prefixos)), Decimal("0.00"))
            for i in range(3)
        ]
        valores_livro = totais_livro[titulo]
        for i, campo in enumerate(CAMPOS):
            linhas.append(_linha("TOTAL", titulo, campo, valores_sped[i], valores_livro[i]))

    for numero, (rotulo, indice) in MAPA_APURACAO.items():
        if numero in apuracao:
            valor = _fiscal_moeda(e110[indice] if len(e110) > indice else "")
            linhas.append(_linha("APURACAO", f"E110 / {numero}", rotulo, valor, apuracao[numero]))
        else:
            linhas.append(_linha("APURACAO", f"E110 / {numero}", rotulo, None, None,
                                "Campo não identificado na página de apuração."))

    diferencas_valores = {
        l.referencia.replace(".", ""): l.diferenca
        for l in linhas if l.grupo == "CFOP" and l.campo == "Valor contábil"
        and l.diferenca is not None and l.diferenca >= CENTAVO
    }
    detalhes_cte = []
    for cte in ctes:
        documento = _validar_data(cte["emissao"]) if cte["emissao"] else None
        entrada = _validar_data(cte["entrada"]) if cte["entrada"] else None
        if documento and entrada and not (ini_sped <= documento <= fim_sped) and ini_sped <= entrada <= fim_sped:
            novo = dict(cte)
            novo["observacao"] = (
                "Emissão fora da competência e entrada no mês: confirmar critério de inclusão no RAICMS."
            )
            novo["emissao"] = documento.strftime("%d/%m/%Y")
            novo["entrada"] = entrada.strftime("%d/%m/%Y")
            detalhes_cte.append(novo)
            if diferencas_valores.get(cte["cfop"]) == cte["valor"]:
                avisos.append(
                    f"Possível causa da diferença CFOP {cte['cfop']}: CT-e {cte['numero']}, "
                    f"emissão {documento:%d/%m/%Y}, entrada {entrada:%d/%m/%Y}, "
                    f"valor R$ {_moeda(cte['valor'])}. Conferir com a contabilidade."
                )

    # Relacionamento documental por CFOP: não inventar omissões por nota, já
    # que o livro RAICMS fornecido só mostra somatórios por operação.
    documentos_conferir = []
    for doc in docs_fiscais:
        dif = diferencas_valores.get(doc["cfop"])
        if dif is None or abs(dif) < CENTAVO:
            continue
        data_emissao = _validar_data(doc["emissao"]) if doc["emissao"] else None
        data_entrada = _validar_data(doc["entrada"]) if doc["entrada"] else None
        fora_emissao = bool(data_emissao and not (ini_sped <= data_emissao <= fim_sped))
        entrada_no_periodo = bool(data_entrada and ini_sped <= data_entrada <= fim_sped)
        valor_igual_diferenca = doc["valor"] == abs(dif)
        prioridade_alta = fora_emissao and entrada_no_periodo and valor_igual_diferenca
        if prioridade_alta:
            motivo = (
                "Emissão fora da competência e entrada dentro do mês; "
                "valor igual à diferença do CFOP. Hipótese de critério de data."
            )
            acao = (
                "Conferir CT-e/NF-e e lançamento no livro analítico da contabilidade; "
                "verificar competência antes de qualquer ajuste."
            )
        elif fora_emissao and entrada_no_periodo:
            motivo = (
                "Emissão fora da competência, entrada dentro do mês; "
                "comparar o critério de período da contabilidade."
            )
            acao = "Solicitar relatório analítico da contabilidade por documento para confrontar."
        else:
            motivo = (
                "Documento integra o CFOP divergente, mas o RAICMS não identifica "
                "qual(is) documento(s) gerou(aram) a diferença."
            )
            acao = "Cruzar a chave com a escrituração analítica antes de corrigir."
        documentos_conferir.append({
            "prioridade": "ALTA" if prioridade_alta else "CONFERIR",
            "tipo": doc["tipo"], "numero": doc["numero"],
            "serie": doc["serie"], "chave": doc["chave"],
            "cfop": doc["cfop"][0] + "." + doc["cfop"][1:],
            "emissao": data_emissao.strftime("%d/%m/%Y") if data_emissao else "",
            "entrada": data_entrada.strftime("%d/%m/%Y") if data_entrada else "",
            "valor": doc["valor"], "diferenca_cfop": dif,
            "linha": doc["linha"], "motivo": motivo, "acao": acao,
        })
    documentos_conferir.sort(
        key=lambda d: (d["prioridade"] != "ALTA", d["cfop"], d["numero"], d["chave"])
    )
    if documentos_conferir:
        avisos.append(
            f"{len(documentos_conferir)} documento(s) relacionado(s) a CFOPs com diferença; "
            f"{sum(d['prioridade'] == 'ALTA' for d in documentos_conferir)} com prioridade alta. "
            "Sem livro analítico contábil, nenhuma nota é classificada como erro confirmado."
        )

    ordem = {"DIVERGÊNCIA": 0, "REVISAR": 1, "CONCILIADO": 2}
    linhas.sort(key=lambda item: (ordem[item.situacao], item.grupo, item.referencia, item.campo))
    return ResultadoRAICMS(
        cnpj_sped, ini_sped.strftime("%m/%Y"), linhas, avisos,
        str(arquivo_sped), str(arquivo_pdf), detalhes_cte, documentos_conferir,
    )
