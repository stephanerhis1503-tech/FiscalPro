"""Conciliação documental de EFD Fiscal, EFD-Contribuições e relatório contábil.

Leitura apenas: não reescreve SPED, não presume créditos tributários e
não equipara a soma de documentos à apuração ou aos saldos do razão.
"""
from __future__ import annotations

import csv
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Iterable

from src.sped.leitor import LeitorSPEDUnificado

FONTES = ("FISCAL", "CONTRIBUICOES", "CONTABILIDADE")
CENTAVO = Decimal("0.01")


class ErroConciliacao(ValueError):
    """Arquivo com estrutura incompatível com uma conferência documental segura."""


@dataclass(frozen=True)
class DocumentoConciliacao:
    fonte: str
    registro: str
    numero: str
    serie: str = ""
    modelo: str = ""
    chave: str = ""
    operacao: str = ""
    data: str = ""
    valor: Decimal | None = None
    icms: Decimal | None = None
    pis: Decimal | None = None
    cofins: Decimal | None = None
    origem: str = ""


@dataclass
class LinhaConciliacao:
    fiscal: DocumentoConciliacao | None
    contribuicoes: DocumentoConciliacao | None
    contabilidade: DocumentoConciliacao | None
    situacao: str
    detalhes: str
    repetidos: bool = False

    @property
    def documento(self) -> DocumentoConciliacao:
        return self.fiscal or self.contribuicoes or self.contabilidade  # type: ignore[return-value]

    @property
    def numero(self) -> str:
        return self.documento.numero

    @property
    def chave(self) -> str:
        for doc in (self.fiscal, self.contribuicoes, self.contabilidade):
            if doc and doc.chave:
                return doc.chave
        return ""

    def diferenca(self, primeira: str, segunda: str) -> Decimal | None:
        a = getattr(self, primeira)
        b = getattr(self, segunda)
        if a is None or b is None or a.valor is None or b.valor is None:
            return None
        return a.valor - b.valor


@dataclass
class ResultadoConciliacao:
    cnpj: str
    competencia: str
    linhas: list[LinhaConciliacao]
    avisos: list[str]
    caminhos: dict[str, str]
    totais: dict[str, Decimal]
    quantidades: dict[str, int]

    @property
    def conciliados(self) -> int:
        return sum(l.situacao == "CONCILIADO" for l in self.linhas)

    @property
    def divergencias(self) -> int:
        return sum(l.situacao == "DIVERGÊNCIA" for l in self.linhas)

    @property
    def revisar(self) -> int:
        return sum(l.situacao == "REVISAR" for l in self.linhas)

    def salvar_excel(self, destino: str | Path) -> Path:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter

        caminho = Path(destino)
        livro = Workbook()
        resumo = livro.active
        resumo.title = "Resumo"
        resumo.append(["FISCALPRO | CONCILIAÇÃO SPED × CONTABILIDADE"])
        resumo.append(["CNPJ", self.cnpj])
        resumo.append(["Competência", self.competencia])
        resumo.append(["Condição", "Conferência documental - não transmitir / não apurar"])
        resumo.append([])
        resumo.append(["Fonte", "Documentos lidos", "Soma VL_DOC / valor do relatório"])
        nomes = {
            "FISCAL": "EFD ICMS/IPI",
            "CONTRIBUICOES": "EFD-Contribuições",
            "CONTABILIDADE": "Contabilidade",
        }
        for fonte in FONTES:
            resumo.append([nomes[fonte], self.quantidades[fonte], float(self.totais[fonte])])
            resumo.cell(resumo.max_row, 3).number_format = '#,##0.00'
        resumo.append([])
        resumo.append(["Situação", "Quantidade"])
        for status, qtd in Counter(l.situacao for l in self.linhas).items():
            resumo.append([status, qtd])
        resumo.append([])
        resumo.append(["Avisos e limites da comparação"])
        for aviso in self.avisos:
            resumo.append([aviso])
        resumo.append(["A EFD-Contribuições pode omitir documentos sem repercussão em PIS/COFINS."])
        resumo.append(["Serviços A100 não são exigidos no EFD Fiscal para esta comparação."])
        resumo.append(["Somas documentais não representam necessariamente E110, M200/M600 ou razão contábil."])

        cabecalho = [
            "Situação", "Detalhes / motivo", "Registro", "Operação", "Número", "Série",
            "Modelo", "Chave", "Valor EFD Fiscal", "Valor EFD Contrib.",
            "Valor Contabilidade", "Dif. Fiscal × Contrib.",
            "Dif. Fiscal × Contab.", "Dif. Contrib. × Contab.",
            "ICMS EFD Fiscal", "ICMS Contabilidade",
            "PIS EFD Contrib.", "PIS Contabilidade",
            "COFINS EFD Contrib.", "COFINS Contabilidade",
            "Origem Fiscal", "Origem Contrib.", "Origem Contabilidade",
        ]
        aba = livro.create_sheet("Conciliação")
        aba.append(cabecalho)
        for linha in self.linhas:
            f, c, b = linha.fiscal, linha.contribuicoes, linha.contabilidade
            doc = linha.documento
            aba.append([
                linha.situacao, linha.detalhes, doc.registro, _nome_operacao(doc.operacao),
                doc.numero, doc.serie, doc.modelo, linha.chave,
                _excel_moeda(f.valor if f else None),
                _excel_moeda(c.valor if c else None),
                _excel_moeda(b.valor if b else None),
                _excel_moeda(linha.diferenca("fiscal", "contribuicoes")),
                _excel_moeda(linha.diferenca("fiscal", "contabilidade")),
                _excel_moeda(linha.diferenca("contribuicoes", "contabilidade")),
                _excel_moeda(f.icms if f else None),
                _excel_moeda(b.icms if b else None),
                _excel_moeda(c.pis if c else None),
                _excel_moeda(b.pis if b else None),
                _excel_moeda(c.cofins if c else None),
                _excel_moeda(b.cofins if b else None),
                f.origem if f else "", c.origem if c else "", b.origem if b else "",
            ])
        aba.freeze_panes = "E2"
        aba.auto_filter.ref = f"A1:W{aba.max_row}"
        aba.sheet_view.showGridLines = False
        for col in range(9, 21):
            for row in range(2, aba.max_row + 1):
                aba.cell(row, col).number_format = '#,##0.00;[Red]-#,##0.00'

        pendencias = livro.create_sheet("Pendências")
        pendencias.append(cabecalho[:8] + ["Origem Fiscal", "Origem Contrib.", "Origem Contabilidade"])
        for linha in self.linhas:
            if linha.situacao == "CONCILIADO":
                continue
            f, c, b = linha.fiscal, linha.contribuicoes, linha.contabilidade
            d = linha.documento
            pendencias.append([
                linha.situacao, linha.detalhes, d.registro, _nome_operacao(d.operacao),
                d.numero, d.serie, d.modelo, linha.chave,
                f.origem if f else "", c.origem if c else "", b.origem if b else "",
            ])
        pendencias.freeze_panes = "E2"
        pendencias.auto_filter.ref = f"A1:K{pendencias.max_row}"

        for planilha in livro:
            planilha.sheet_view.showGridLines = False
            for celula in planilha[1]:
                celula.fill = PatternFill("solid", fgColor="174A73")
                celula.font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
                celula.alignment = Alignment(vertical="center")
            planilha.row_dimensions[1].height = 27
            if planilha.title == "Resumo":
                planilha.column_dimensions["A"].width = 90
                planilha.column_dimensions["B"].width = 20
                planilha.column_dimensions["C"].width = 28
            else:
                larguras = [16, 65, 12, 15, 15, 10, 11, 49] + [21] * 12 + [29] * 3
                if planilha.title == "Pendências":
                    larguras = [16, 65, 12, 15, 15, 10, 11, 49, 29, 29, 29]
                for indice, largura in enumerate(larguras, 1):
                    planilha.column_dimensions[get_column_letter(indice)].width = largura
                for linha_excel in planilha.iter_rows(min_row=2):
                    status = linha_excel[0].value
                    cor = (
                        "FFF0D9" if status == "REVISAR"
                        else "FCE8E6" if status == "DIVERGÊNCIA"
                        else "E8F5EC"
                    )
                    for celula in linha_excel:
                        celula.fill = PatternFill("solid", fgColor=cor)
                        celula.alignment = Alignment(vertical="top", wrap_text=False)
        livro.save(caminho)
        return caminho

    def salvar_pdf(self, destino: str | Path) -> Path:
        """Resumo gerencial em PDF; os detalhes extensos permanecem no Excel."""
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_LEFT
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
        from xml.sax.saxutils import escape

        destino = Path(destino)
        documento = SimpleDocTemplate(str(destino), pagesize=A4, leftMargin=35,
                                      rightMargin=35, topMargin=30, bottomMargin=30)
        estilos = getSampleStyleSheet()
        subtitulo = ParagraphStyle(
            "ConcilSubtitulo", parent=estilos["Normal"], fontSize=9, leading=13, spaceAfter=10,
        )
        pequeno = ParagraphStyle(
            "ConcilPequeno", parent=estilos["Normal"], fontSize=7.5, leading=10,
            alignment=TA_LEFT, wordWrap="CJK",
        )
        elementos = []
        logo = Path(__file__).resolve().parents[2] / "assets" / "fiscalpro_logo_horizontal.png"
        if logo.is_file():
            try:
                imagem = Image(str(logo))
                proporcao = imagem.imageHeight / max(1, imagem.imageWidth)
                imagem.drawWidth = 132
                imagem.drawHeight = 132 * proporcao
                elementos.append(imagem)
            except Exception:
                pass
        elementos.append(Paragraph("CONCILIAÇÃO SPED × CONTABILIDADE", estilos["Heading2"]))
        elementos.append(Paragraph(
            f"CNPJ: {escape(self.cnpj)} | Competência: {escape(self.competencia)}", subtitulo
        ))
        total = len(self.linhas)
        metricas = [
            ["Documentos únicos / grupos", str(total)],
            ["Conciliados", str(self.conciliados)],
            ["Divergências de valores", str(self.divergencias)],
            ["Pendentes de revisão", str(self.revisar)],
        ]
        tabela = Table(metricas, colWidths=[270, 200], hAlign="LEFT")
        tabela.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.whitesmoke),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        elementos.extend([tabela, Spacer(1, 12)])
        elementos.append(Paragraph("Documentos analisados por origem", estilos["Heading3"]))
        for fonte in FONTES:
            elementos.append(Paragraph(
                f"{escape(fonte)}: {self.quantidades[fonte]} documento(s); "
                f"soma de valores R$ {_moeda_pt(self.totais[fonte])}", subtitulo
            ))
        elementos.append(Paragraph("Pendências de maior prioridade (até 25)", estilos["Heading3"]))
        pendentes = [l for l in self.linhas if l.situacao != "CONCILIADO"][:25]
        if pendentes:
            dados = [[Paragraph("Nota / chave", pequeno),
                      Paragraph("Situação", pequeno), Paragraph("Motivo", pequeno)]]
            for linha in pendentes:
                ident = linha.numero or linha.chave[:22] or "(sem número)"
                dados.append([
                    Paragraph(escape(ident), pequeno),
                    Paragraph(escape(linha.situacao), pequeno),
                    Paragraph(escape(linha.detalhes[:175]), pequeno),
                ])
            tab = Table(dados, colWidths=[103, 85, 282], repeatRows=1, hAlign="LEFT")
            tab.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#174A73")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("LINEBELOW", (0, 0), (-1, -1), 0.35, colors.lightgrey),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.whitesmoke]),
            ]))
            elementos.extend([tab, Spacer(1, 12)])
        else:
            elementos.append(Paragraph("Nenhuma pendência detectada nos campos comparados.", subtitulo))
        elementos.append(Paragraph("Limitações / conferências obrigatórias", estilos["Heading3"]))
        for aviso in (self.avisos[:8] + [
            "Ausência em uma EFD não é irregularidade automática; avaliar regime e escrituração.",
            "Este relatório é apenas de leitura; não substitui PVA, PGE, apuração, balancete ou razão.",
        ]):
            elementos.append(Paragraph("• " + escape(aviso), pequeno))
            elementos.append(Spacer(1, 4))
        documento.build(elementos)
        return destino


def _excel_moeda(valor: Decimal | None) -> float | None:
    return float(valor) if valor is not None else None


def _moeda_pt(valor: Decimal) -> str:
    return f"{valor:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _normalizar(valor: object) -> str:
    texto = unicodedata.normalize("NFKD", str(valor or ""))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^A-Z0-9]+", " ", texto.upper()).strip()


def _texto(valor: object) -> str:
    if valor is None:
        return ""
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        if float(valor).is_integer():
            return str(int(valor))
    return str(valor).strip()


def _numero(valor: object) -> str:
    raw = _texto(valor)
    return raw.lstrip("0") or "0" if raw.isdigit() else raw.upper()


def _chave(valor: object) -> str:
    raw = _texto(valor)
    digitos = re.sub(r"\D", "", raw)
    return digitos if len(digitos) == 44 and raw.replace(" ", "").replace("-", "").isdigit() else ""


def _valor(valor: object, origem: str) -> Decimal | None:
    if valor is None or str(valor).strip() == "":
        return None
    if isinstance(valor, bool):
        raise ErroConciliacao(f"Valor monetário inválido em {origem}.")
    texto = str(valor).strip().replace("\xa0", "").replace(" ", "").replace("R$", "")
    if texto.startswith("(") and texto.endswith(")"):
        texto = "-" + texto[1:-1]
    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    try:
        return Decimal(texto).quantize(CENTAVO)
    except (InvalidOperation, ValueError) as erro:
        raise ErroConciliacao(f"Valor monetário inválido em {origem}: {valor!r}") from erro


def _campo(campos: list[str], indice: int) -> str:
    return campos[indice].strip() if indice < len(campos) else ""


def _operacao(valor: object) -> str:
    v = _normalizar(valor)
    if v in {"0", "E", "ENTRADA", "COMPRA", "COMPRAS", "RECEBIMENTO"}:
        return "0"
    if v in {"1", "S", "SAIDA", "VENDA", "VENDAS", "EMISSAO"}:
        return "1"
    return ""


def _nome_operacao(valor: str) -> str:
    return {"0": "Entrada", "1": "Saída"}.get(valor, "Não informada")


def _modelo(valor: object) -> str:
    v = _normalizar(valor)
    if v in {"NF E", "NFE", "NOTA FISCAL ELETRONICA", "55"}:
        return "55"
    if v in {"CT E", "CTE", "57"}:
        return "57"
    if v in {"NFS E", "NFSE", "NOTA FISCAL DE SERVICO", "SERVICO", "SERVICOS"}:
        return "SERVICO"
    return _texto(valor)


def _data(valor: object) -> str:
    if isinstance(valor, (datetime, date)):
        return valor.strftime("%d/%m/%Y")
    txt = _texto(valor)
    if re.fullmatch(r"\d{8}", txt):
        try:
            return datetime.strptime(txt, "%d%m%Y").strftime("%d/%m/%Y")
        except ValueError:
            return txt
    return txt


def _data_sped(valor: str, origem: str) -> date:
    try:
        return datetime.strptime(valor, "%d%m%Y").date()
    except ValueError as erro:
        raise ErroConciliacao(f"Data do registro 0000 inválida em {origem}: {valor!r}") from erro


def _ler_sped(caminho: str | Path, fonte: str) -> tuple[str, date, date, list[DocumentoConciliacao], list[str]]:
    caminho = Path(caminho)
    linhas, _ = LeitorSPEDUnificado().ler(caminho)
    meta = None
    documentos: list[DocumentoConciliacao] = []
    ignorados = Counter()
    for numero_linha, registro, p in LeitorSPEDUnificado.iterar_registros(linhas):
        if registro == "0000" and meta is None:
            meta = p
            continue
        if registro not in ({"C100", "D100"} if fonte == "FISCAL" else {"C100", "D100", "A100"}):
            if fonte == "CONTRIBUICOES" and registro == "F100":
                ignorados["F100"] += 1
            continue
        if registro == "C100":
            if _campo(p, 6) in {"02", "03", "04", "05"}:
                ignorados["cancelados/inutilizados"] += 1
                continue
            documento = DocumentoConciliacao(
                fonte, registro, _numero(_campo(p, 8)), _campo(p, 7),
                _modelo(_campo(p, 5)), _chave(_campo(p, 9)),
                _operacao(_campo(p, 2)), _data(_campo(p, 10)),
                _valor(_campo(p, 12), f"{caminho.name}:{numero_linha} C100 VL_DOC"),
                _valor(_campo(p, 22), f"{caminho.name}:{numero_linha} C100 ICMS"),
                _valor(_campo(p, 26), f"{caminho.name}:{numero_linha} C100 PIS"),
                _valor(_campo(p, 27), f"{caminho.name}:{numero_linha} C100 COFINS"),
                f"{caminho.name}:{numero_linha}",
            )
        elif registro == "D100":
            if _campo(p, 6) in {"02", "03", "04", "05"}:
                ignorados["cancelados/inutilizados"] += 1
                continue
            documento = DocumentoConciliacao(
                fonte, registro, _numero(_campo(p, 9)), _campo(p, 7),
                "57", _chave(_campo(p, 10)), _operacao(_campo(p, 2)),
                _data(_campo(p, 11)),
                _valor(_campo(p, 15), f"{caminho.name}:{numero_linha} D100 VL_DOC"),
                _valor(_campo(p, 20), f"{caminho.name}:{numero_linha} D100 ICMS"),
                None, None, f"{caminho.name}:{numero_linha}",
            )
        else:  # A100 só na EFD-Contribuições, serviços sem par obrigatório na EFD Fiscal
            if _campo(p, 5) in {"02", "03", "04", "05"}:
                ignorados["cancelados/inutilizados"] += 1
                continue
            documento = DocumentoConciliacao(
                fonte, registro, _numero(_campo(p, 8)), _campo(p, 6),
                "SERVICO", _chave(_campo(p, 9)), _operacao(_campo(p, 2)),
                _data(_campo(p, 10)),
                _valor(_campo(p, 12), f"{caminho.name}:{numero_linha} A100 VL_DOC"),
                None,
                _valor(_campo(p, 16), f"{caminho.name}:{numero_linha} A100 PIS"),
                _valor(_campo(p, 18), f"{caminho.name}:{numero_linha} A100 COFINS"),
                f"{caminho.name}:{numero_linha}",
            )
        if documento.numero or documento.chave:
            documentos.append(documento)
        else:
            ignorados["sem identificador"] += 1
    if meta is None:
        raise ErroConciliacao(f"Registro 0000 ausente em {caminho.name}.")
    indices = (4, 5, 7) if fonte == "FISCAL" else (6, 7, 9)
    inicio = _data_sped(_campo(meta, indices[0]), caminho.name)
    fim = _data_sped(_campo(meta, indices[1]), caminho.name)
    cnpj = re.sub(r"\D", "", _campo(meta, indices[2]))
    if len(cnpj) != 14 or inicio > fim:
        raise ErroConciliacao(f"Registro 0000 inválido em {caminho.name}: confira CNPJ e período.")
    # Rejeita troca de posição entre SPED Fiscal e EFD-Contribuições.
    if fonte == "FISCAL" and not re.fullmatch(r"\d{8}", _campo(meta, 4)):
        raise ErroConciliacao("Selecione a EFD ICMS/IPI no campo SPED Fiscal.")
    if fonte == "CONTRIBUICOES" and not re.fullmatch(r"\d{8}", _campo(meta, 6)):
        raise ErroConciliacao("Selecione a EFD-Contribuições no campo correspondente.")
    avisos = [f"{caminho.name}: {quantidade} registro(s) {nome} não comparado(s) por documento."
              for nome, quantidade in ignorados.items()]
    return cnpj, inicio, fim, documentos, avisos


ALIAS = {
    "chave": {"CHAVE", "CHAVE DE ACESSO", "CHAVE NFE", "CHAVE NF E", "CHV NFE",
              "CHAVE CTE", "CHAVE CT E", "CHV CTE", "CHAVE NFSE", "CHAVE NFS E"},
    "numero": {"NUMERO", "NUM DOC", "NUMERO DO DOCUMENTO", "NUMERO DOCUMENTO",
               "NUMERO DA NOTA", "N NOTA", "N NF", "NOTA FISCAL", "NF", "NFE",
               "DOCUMENTO", "NUMERO NF", "NF NUMERO", "NO DOCUMENTO"},
    "serie": {"SERIE", "SERIE NF", "SERIE DOCUMENTO", "SER"},
    "modelo": {"MODELO", "MODELO DOCUMENTO", "MODELO NF", "COD MOD", "TIPO DOCUMENTO"},
    "operacao": {"OPERACAO", "TIPO OPERACAO", "IND OPER", "ENTRADA SAIDA",
                 "ENTRADA OU SAIDA", "MOVIMENTO", "TIPO MOVIMENTO"},
    "data": {"DATA", "DATA EMISSAO", "DT DOC", "EMISSAO", "DATA NOTA", "DATA DOCUMENTO"},
    "valor": {"VALOR", "VALOR TOTAL", "VALOR TOTAL NF", "VALOR DOCUMENTO",
              "VALOR DO DOCUMENTO", "VALOR DA NOTA", "VL DOC", "VALOR NF",
              "VALOR NOTA", "TOTAL NF", "TOTAL NOTA", "VLR NOTA", "VLR DOCUMENTO"},
    "icms": {"ICMS", "VALOR ICMS", "VL ICMS", "ICMS DESTACADO"},
    "pis": {"PIS", "VALOR PIS", "VL PIS"},
    "cofins": {"COFINS", "VALOR COFINS", "VL COFINS"},
    "cnpj_empresa": {"CNPJ EMPRESA", "CNPJ ESTABELECIMENTO", "CNPJ FILIAL"},
}


def _mapear_cabecalho(cabecalho: Iterable[object]) -> dict[str, int]:
    mapa: dict[str, int] = {}
    for indice, campo in enumerate(cabecalho):
        valor = _normalizar(campo)
        for chave, aliases in ALIAS.items():
            if valor in aliases and chave not in mapa:
                mapa[chave] = indice
                break
    return mapa


def _linhas_relatorio(caminho: Path):
    sufixo = caminho.suffix.lower()
    if sufixo in {".xlsx", ".xlsm"}:
        from openpyxl import load_workbook

        livro = load_workbook(caminho, read_only=True, data_only=True)
        try:
            for planilha in livro:
                yield planilha.title, planilha.iter_rows(values_only=True)
        finally:
            # Os geradores são consumidos inteiros antes do fechamento.
            livro.close()
    elif sufixo in {".csv", ".txt"}:
        ultimo = None
        for encoding in ("utf-8-sig", "cp1252"):
            try:
                with caminho.open("r", encoding=encoding, newline="") as stream:
                    amostra = stream.read(8192)
                    stream.seek(0)
                    try:
                        formato = csv.Sniffer().sniff(amostra, delimiters=";,\t|")
                        leitor = csv.reader(stream, formato)
                    except csv.Error:
                        leitor = csv.reader(stream, delimiter=";")
                    yield "Relatório", list(leitor)
                return
            except UnicodeDecodeError as erro:
                ultimo = erro
        raise ErroConciliacao("Não foi possível ler a codificação do relatório.") from ultimo
    else:
        raise ErroConciliacao("O relatório contábil deve ser XLSX, XLSM, CSV ou TXT tabular.")


def _ler_contabilidade(caminho: str | Path, cnpj: str) -> tuple[list[DocumentoConciliacao], list[str]]:
    caminho = Path(caminho)
    documentos: list[DocumentoConciliacao] = []
    avisos: list[str] = []
    encontrou_cabecalho = False
    for nome_aba, linhas in _linhas_relatorio(caminho):
        mapa = None
        for numero_linha, valores in enumerate(linhas, 1):
            if mapa is None:
                candidato = _mapear_cabecalho(valores)
                if ("chave" in candidato or "numero" in candidato) and "valor" in candidato:
                    mapa = candidato
                    encontrou_cabecalho = True
                elif numero_linha >= 30:
                    break
                continue

            def celula(campo: str):
                indice = mapa.get(campo)
                return valores[indice] if indice is not None and indice < len(valores) else None

            raw_numero = _texto(celula("numero"))
            chave = _chave(celula("chave"))
            if _normalizar(raw_numero).startswith(("TOTAL", "SUBTOTAL")):
                continue
            if not chave and not raw_numero:
                continue
            if celula("chave") and not chave:
                avisos.append(f"{nome_aba}:{numero_linha}: chave inválida/numérica longa; confira o campo como texto.")
            if "cnpj_empresa" in mapa:
                cnpj_relatorio = re.sub(r"\D", "", _texto(celula("cnpj_empresa")))
                if cnpj_relatorio and cnpj_relatorio != cnpj:
                    raise ErroConciliacao(
                        f"CNPJ da empresa diferente no relatório contábil em {nome_aba}:{numero_linha}."
                    )
            origem = f"{caminho.name} / {nome_aba}:{numero_linha}"
            valor = _valor(celula("valor"), origem + " valor")
            if valor is None:
                avisos.append(f"{nome_aba}:{numero_linha}: valor não informado; conferir na origem.")
            documentos.append(DocumentoConciliacao(
                "CONTABILIDADE", "RELATORIO", _numero(raw_numero),
                _texto(celula("serie")), _modelo(celula("modelo")), chave,
                _operacao(celula("operacao")), _data(celula("data")),
                valor, _valor(celula("icms"), origem + " ICMS"),
                _valor(celula("pis"), origem + " PIS"),
                _valor(celula("cofins"), origem + " COFINS"), origem,
            ))
    if not encontrou_cabecalho:
        raise ErroConciliacao(
            "Não encontrei colunas de número/chave e valor no relatório contábil. "
            "Exporte o livro de lançamentos por documento em Excel ou CSV, com cabeçalho."
        )
    if not documentos:
        raise ErroConciliacao("O relatório contábil não contém documentos identificáveis.")
    return documentos, avisos


@dataclass
class _Grupo:
    documentos: dict[str, list[DocumentoConciliacao]] = field(default_factory=dict)
    ambiguo: bool = False

    def todos(self) -> list[DocumentoConciliacao]:
        return [d for itens in self.documentos.values() for d in itens]

    def incluir(self, doc: DocumentoConciliacao) -> None:
        self.documentos.setdefault(doc.fonte, []).append(doc)


def _candidatos(doc: DocumentoConciliacao, grupos: list[_Grupo]) -> list[_Grupo]:
    if doc.chave:
        exatos = [g for g in grupos if any(d.chave == doc.chave for d in g.todos())]
        if exatos:
            return exatos
    if not doc.numero:
        return []
    possiveis = []
    for grupo in grupos:
        for outro in grupo.todos():
            if outro.numero != doc.numero:
                continue
            if doc.chave and outro.chave and doc.chave != outro.chave:
                continue
            if doc.serie and outro.serie and doc.serie != outro.serie:
                continue
            if doc.operacao and outro.operacao and doc.operacao != outro.operacao:
                continue
            if doc.modelo and outro.modelo and doc.modelo != outro.modelo:
                continue
            possiveis.append(grupo)
            break
    return possiveis


def _avaliar(grupo: _Grupo) -> LinhaConciliacao:
    f = grupo.documentos.get("FISCAL", [])
    c = grupo.documentos.get("CONTRIBUICOES", [])
    b = grupo.documentos.get("CONTABILIDADE", [])
    fiscal, contrib, contab = f[0] if f else None, c[0] if c else None, b[0] if b else None
    envolvidos = [doc for doc in (fiscal, contrib, contab) if doc]
    notas = []
    if grupo.ambiguo:
        notas.append("Vínculo incerto: há mais de um documento possível com esse número.")
    if any(len(grupo.documentos.get(fonte, [])) > 1 for fonte in FONTES):
        notas.append("Documentos repetidos na mesma fonte; valores não foram somados.")
    servico = contrib is not None and contrib.registro == "A100"
    if not fiscal and not servico:
        notas.append("Não localizado no SPED Fiscal.")
    if not contrib:
        notas.append("Não localizado na EFD-Contribuições (verificar obrigatoriedade/efeito tributário).")
    if not contab:
        notas.append("Não localizado no relatório da contabilidade.")
    if len({d.numero for d in envolvidos if d.numero}) > 1:
        notas.append("Número divergente entre arquivos para a mesma chave.")
    for a, bdoc, rotulo in (
        (fiscal, contrib, "Fiscal × Contribuições"),
        (fiscal, contab, "Fiscal × Contabilidade"),
        (contrib, contab, "Contribuições × Contabilidade"),
    ):
        if a and bdoc and a.valor is not None and bdoc.valor is not None:
            if abs(a.valor - bdoc.valor) > CENTAVO:
                notas.append(f"Valor {rotulo}: R$ {_moeda_pt(a.valor)} × R$ {_moeda_pt(bdoc.valor)}.")
    for esped, campo, nome in (
        (fiscal, "icms", "ICMS Fiscal × Contabilidade"),
        (contrib, "pis", "PIS Contribuições × Contabilidade"),
        (contrib, "cofins", "COFINS Contribuições × Contabilidade"),
    ):
        if esped and contab:
            valor_efd = getattr(esped, campo)
            valor_contabil = getattr(contab, campo)
            if valor_efd is not None and valor_contabil is not None:
                if abs(valor_efd - valor_contabil) > CENTAVO:
                    notas.append(f"{nome}: R$ {_moeda_pt(valor_efd)} × R$ {_moeda_pt(valor_contabil)}.")
    if grupo.ambiguo or any(len(grupo.documentos.get(f, [])) > 1 for f in FONTES):
        situacao = "REVISAR"
    elif any(n.startswith(("Valor ", "ICMS ", "PIS ", "COFINS ", "Número ")) for n in notas):
        situacao = "DIVERGÊNCIA"
    elif notas:
        situacao = "REVISAR"
    else:
        situacao = "CONCILIADO"
    return LinhaConciliacao(fiscal, contrib, contab, situacao,
                             " ".join(notas) if notas else "Valores documentais conferidos.",
                             repetidos=any(len(grupo.documentos.get(f, [])) > 1 for f in FONTES))


def conciliar_arquivos(
    arquivo_fiscal: str | Path,
    arquivo_contribuicoes: str | Path,
    relatorio_contabilidade: str | Path,
) -> ResultadoConciliacao:
    """Concilia três fontes, exigindo identidade do estabelecimento e do período SPED."""
    arquivos = [Path(x) for x in (arquivo_fiscal, arquivo_contribuicoes, relatorio_contabilidade)]
    for arquivo in arquivos:
        if not arquivo.is_file():
            raise ErroConciliacao(f"Arquivo não encontrado: {arquivo}")
    cnpj_f, inicio_f, fim_f, fiscal, avisos_f = _ler_sped(arquivos[0], "FISCAL")
    cnpj_c, inicio_c, fim_c, contrib, avisos_c = _ler_sped(arquivos[1], "CONTRIBUICOES")
    if cnpj_f != cnpj_c:
        raise ErroConciliacao(
            f"CNPJ diferente entre os SPEDs: {cnpj_f} (Fiscal) e {cnpj_c} (Contribuições)."
        )
    if (inicio_f, fim_f) != (inicio_c, fim_c):
        raise ErroConciliacao(
            f"Competência diferente entre os SPEDs: {inicio_f:%d/%m/%Y} a {fim_f:%d/%m/%Y} "
            f"e {inicio_c:%d/%m/%Y} a {fim_c:%d/%m/%Y}."
        )
    contab, avisos_b = _ler_contabilidade(arquivos[2], cnpj_f)
    grupos: list[_Grupo] = []
    for documento in fiscal + contrib + contab:
        candidatos = _candidatos(documento, grupos)
        if len(candidatos) == 1:
            candidatos[0].incluir(documento)
        elif len(candidatos) > 1:
            grupo = _Grupo(ambiguo=True)
            grupo.incluir(documento)
            grupos.append(grupo)
        else:
            grupo = _Grupo()
            grupo.incluir(documento)
            grupos.append(grupo)
    linhas = [_avaliar(g) for g in grupos]
    ordem = {"DIVERGÊNCIA": 0, "REVISAR": 1, "CONCILIADO": 2}
    linhas.sort(key=lambda l: (ordem[l.situacao], l.numero, l.chave))
    fontes = {"FISCAL": fiscal, "CONTRIBUICOES": contrib, "CONTABILIDADE": contab}
    totais = {f: sum((d.valor for d in docs if d.valor is not None), Decimal("0.00"))
              for f, docs in fontes.items()}
    quantidades = {f: len(docs) for f, docs in fontes.items()}
    competencia = (
        inicio_f.strftime("%m/%Y") if inicio_f.month == fim_f.month and inicio_f.year == fim_f.year
        else f"{inicio_f:%d/%m/%Y} a {fim_f:%d/%m/%Y}"
    )
    avisos = avisos_f + avisos_c + avisos_b
    avisos.append("Conferir valores por nota; diferenças em créditos e tributos não são conclusões automáticas.")
    if any(d.registro == "A100" for d in contrib):
        avisos.append("Notas de serviços A100 analisadas apenas com a contabilidade; não exigidas no Fiscal.")
    return ResultadoConciliacao(
        cnpj_f, competencia, linhas, avisos,
        dict(zip(FONTES, [str(x) for x in arquivos])),
        totais, quantidades,
    )
