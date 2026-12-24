"""Pre-conciliacao assistida GNRE x NF-e para o gerador SPED XML.

Le apenas a planilha de conferencia, nunca cria E316, nunca presume
pagamento e nao altera os valores da apuracao. Guias de outro CNPJ,
notas canceladas, valores divergentes e faltas de guia nao viram
obrigacoes automaticamente. Destinado a revisao antes do PVA.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from collections.abc import Mapping, Sequence
import re


_CODIGOS_GNRE = {
    "100102": "VL_ICMS_UF_DEST",
    "100129": "VL_FCP_UF_DEST",
}
_CABECALHO = (
    "CNPJ emitente", "UF", "Código GNRE", "Doc. de origem",
    "Chave NF-e (guia)", "Valor principal (R$)", "Vencimento",
    "Nº controle GNRE", "Vínculo com XML",
    "Chave NF-e conciliada", "Valor XML (R$)", "Situação",
)


def _valor(valor: object, campo: str) -> Decimal:
    if isinstance(valor, bool) or valor is None:
        raise ValueError(f"{campo}: valor ausente")
    try:
        numero = Decimal(str(valor).strip().replace(",", "."))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{campo}: valor nao numerico") from exc
    if not numero.is_finite() or numero <= 0 or numero != numero.quantize(Decimal("0.01")):
        raise ValueError(f"{campo}: valor nao positivo ou com mais de duas casas")
    return numero


def _data(valor: object, campo: str) -> str:
    if isinstance(valor, (datetime, date)):
        return valor.strftime("%d%m%Y")
    texto = str(valor or "").strip()
    for formato in ("%d/%m/%Y", "%Y-%m-%d", "%d%m%Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(texto, formato).strftime("%d%m%Y")
        except ValueError:
            continue
    raise ValueError(f"{campo}: vencimento invalido")


def preparar_conciliacao_gnre_planilha(
    arquivo: str | Path, *, cnpj: str, competencia: str,
    triagens: Sequence[Mapping[str, object]],
) -> dict[str, object]:
    """Valida linhas conciliadas por chave/UF/valor contra XML; gera SO revisao.

    A planilha nao e comprovante de pagamento, nao define COD_OR e nao
    autoriza criar E316. Apenas guia previamente vinculada ao XML entra na
    lista de candidatos; as demais ficam em revisao, sem exclusao fisica.
    """
    if not re.fullmatch(r"\d{14}", cnpj):
        raise ValueError("CNPJ de destino invalido")
    if not re.fullmatch(r"(0[1-9]|1[0-2])/\d{4}", competencia):
        raise ValueError("Competencia invalida")
    caminho = Path(arquivo)
    if caminho.suffix.lower() != ".xlsx":
        raise ValueError("Selecione a planilha de conciliacao GNRE em XLSX")
    if not caminho.is_file() or caminho.stat().st_size > 15 * 1024 * 1024:
        raise ValueError("Planilha GNRE inexistente ou maior que 15 MB")

    # Dependencia carregada apenas ao importar a planilha. Nao altera o
    # funcionamento de outros modulos ou exige Excel aberto.
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise ValueError("Importacao GNRE requer openpyxl no ambiente FiscalPro") from exc

    mes, ano = competencia.split("/")
    anomes = ano[2:] + mes
    xmls: dict[str, Mapping[str, object]] = {}
    for item in triagens:
        if not isinstance(item, Mapping):
            raise ValueError("Triagem XML invalida")
        chave = str(item.get("chave") or "")
        candidato = item.get("c101_candidato")
        if candidato is None:
            continue
        if not re.fullmatch(r"\d{44}", chave) or not isinstance(candidato, Mapping):
            raise ValueError("Triagem DIFAL possui NF-e ou C101 invalido")
        if chave in xmls:
            raise ValueError("Triagem DIFAL contem NF-e duplicada")
        xmls[chave] = item

    guias: list[dict[str, str]] = []
    revisar: list[dict[str, str]] = []
    controles: set[str] = set()
    try:
        pasta = load_workbook(caminho, read_only=True, data_only=True, keep_links=False)
        try:
            if "GNRE Filial SP" not in pasta.sheetnames:
                raise ValueError("A planilha nao possui a aba 'GNRE Filial SP'")
            aba = pasta["GNRE Filial SP"]
            aba.reset_dimensions()
            cabecalho_encontrado = False
            for numero_linha, linha in enumerate(aba.iter_rows(values_only=True), start=1):
                if numero_linha > 12000:
                    raise ValueError("Planilha com excesso de linhas para a importacao")
                celulas = tuple(linha)
                if not cabecalho_encontrado:
                    if celulas and str(celulas[0] or "").strip() == _CABECALHO[0]:
                        if tuple(str(v or "").strip() for v in celulas[:12]) != _CABECALHO:
                            raise ValueError("Cabecalho da planilha GNRE nao corresponde ao modelo")
                        cabecalho_encontrado = True
                    continue
                if not celulas or all(v is None or str(v).strip() == "" for v in celulas):
                    continue
                if len(celulas) < 12:
                    raise ValueError(f"GNRE linha {numero_linha}: campos insuficientes")
                emitente = re.sub(r"\D", "", str(celulas[0] or ""))
                if emitente != cnpj:
                    raise ValueError(
                        f"GNRE linha {numero_linha}: CNPJ de outro estabelecimento. "
                        "Importe apenas a aba da filial correta."
                    )
                uf = str(celulas[1] or "").strip().upper()
                codigo = str(celulas[2] or "").strip()
                documento = str(celulas[3] or "").strip()
                chave_guia = str(celulas[4] or "").strip()
                controle = str(celulas[7] or "").strip()
                vinculo = str(celulas[8] or "").strip()
                chave_xml = str(celulas[9] or "").strip()
                situacao = str(celulas[11] or "").strip()
                if not re.fullmatch(r"[A-Z]{2}", uf) or not controle:
                    raise ValueError(f"GNRE linha {numero_linha}: UF ou controle invalidos")
                if controle in controles:
                    raise ValueError(f"GNRE controle duplicado: {controle}")
                controles.add(controle)
                valor = _valor(celulas[5], f"GNRE linha {numero_linha}")
                vencimento = _data(celulas[6], f"GNRE linha {numero_linha}")
                base = {
                    "uf": uf, "cod_rec_gnre": codigo, "vl_or": f"{valor:.2f}",
                    "dt_vcto": vencimento, "controle_gnre": controle,
                    "doc_origem": documento,
                    "chave_nf": chave_guia,
                    "situacao": situacao,
                    "pdf_origem": str(celulas[13] or "") if len(celulas) > 13 else "",
                }
                if situacao != "CONFERE_XML" or vinculo != "CONFERE_VALOR":
                    # NF-e cancelada, nao localizada, duvida fiscal e outras
                    # situacoes permanecem fora do lote de obrigacoes.
                    revisar.append(base)
                    continue
                if codigo not in _CODIGOS_GNRE:
                    raise ValueError(f"GNRE linha {numero_linha}: codigo fiscal sem regra de conferencia")
                if not re.fullmatch(r"\d{44}", chave_xml):
                    raise ValueError(f"GNRE linha {numero_linha}: chave conciliada invalida")
                if chave_xml[6:20] != cnpj or chave_xml[2:6] != anomes:
                    raise ValueError(f"GNRE linha {numero_linha}: NF-e fora de CNPJ/competencia")
                if chave_guia:
                    # Quando a GNRE informa chave completa, ela deve ser
                    # identica a da NF-e. Nunca substituir chave divergente.
                    if not re.fullmatch(r"\d{44}", chave_guia) or chave_guia != chave_xml:
                        raise ValueError(f"GNRE linha {numero_linha}: chaves NF-e divergentes")
                    origem_vinculo = "CHAVE_INFORMADA_NA_GNRE"
                else:
                    # Algumas GNREs informam somente o numero da NF-e (ex. CE
                    # e MG). Validar contra os 9 digitos nNF da chave XML,
                    # o CNPJ, a competencia, a UF e o valor. NAO afirmar
                    # que a chave completa constava na GNRE.
                    if (not re.fullmatch(r"\d{1,9}", documento)
                            or int(documento) != int(chave_xml[25:34])):
                        raise ValueError(
                            f"GNRE linha {numero_linha}: numero da NF-e da guia "
                            "nao corresponde a chave da NF-e do XML"
                        )
                    origem_vinculo = "NUMERO_NFE_GNRE_CONCILIADO_COM_XML"
                xml = xmls.get(chave_xml)
                if xml is None or xml.get("uf_destino") != uf:
                    raise ValueError(f"GNRE linha {numero_linha}: NF-e ou UF nao consta como DIFAL")
                if not chave_guia and str(xml.get("numero") or "").strip():
                    numero_xml = str(xml["numero"]).strip()
                    if not numero_xml.isdigit() or int(numero_xml) != int(documento):
                        raise ValueError(
                            f"GNRE linha {numero_linha}: numero da NF-e nao confere com a triagem XML"
                        )
                imposto = xml["c101_candidato"]
                vl_xml = Decimal(str(imposto.get(_CODIGOS_GNRE[codigo]) or "0").replace(",", "."))
                vl_sheet = _valor(celulas[10], f"XML na GNRE linha {numero_linha}")
                if valor != vl_xml or valor != vl_sheet:
                    raise ValueError(f"GNRE linha {numero_linha}: valor do guia nao confere com XML")
                guias.append({
                    **base, "chave_nf": chave_xml,
                    "origem_vinculo": origem_vinculo,
                    "chave_completa_na_guia": bool(chave_guia),
                })
            if not cabecalho_encontrado:
                raise ValueError("Cabecalho da aba GNRE Filial SP nao localizado")
        finally:
            pasta.close()
    except (OSError, KeyError) as exc:
        raise ValueError(f"Falha ao ler planilha GNRE: {exc}") from exc

    if not guias:
        raise ValueError("Nenhuma GNRE conciliada com os XMLs desta filial")
    por_uf: dict[str, dict[str, object]] = {}
    for guia in guias:
        uf = guia["uf"]
        if uf not in por_uf:
            por_uf[uf] = {"quantidade": 0, "total_difal": "0.00", "total_fcp": "0.00"}
        por_uf[uf]["quantidade"] += 1
        chave_total = "total_fcp" if guia["cod_rec_gnre"] == "100129" else "total_difal"
        por_uf[uf][chave_total] = f"{Decimal(por_uf[uf][chave_total]) + Decimal(guia['vl_or']):.2f}"
    com_guia = {x["chave_nf"] for x in guias}
    sem_guia = [
        {"chave_nf": chave, "uf": str(xmls[chave].get("uf_destino") or "")}
        for chave in sorted(set(xmls) - com_guia)
    ]
    return {
        "tipo": "PRE_CONCILIACAO_GNRE_NAO_TRANSMITIR",
        "cnpj_empresa": cnpj,
        "competencia": competencia,
        "arquivo_origem": caminho.name,
        "guias_conciliadas": guias,
        "guias_em_revisao": revisar,
        "nfe_sem_guia_na_planilha": sem_guia,
        "por_uf": dict(sorted(por_uf.items())),
        "quantidade_conciliadas": len(guias),
        "quantidade_vinculo_por_numero": sum(
            g["origem_vinculo"] == "NUMERO_NFE_GNRE_CONCILIADO_COM_XML"
            for g in guias
        ),
        "quantidade_em_revisao": len(revisar),
        "quantidade_nfe_sem_guia": len(sem_guia),
        "documentacao_e316_validada": False,
        "pagamento_comprovado": False,
    }


def formatar_conciliacao_gnre_planilha(preview: Mapping[str, object]) -> str:
    if preview.get("tipo") != "PRE_CONCILIACAO_GNRE_NAO_TRANSMITIR":
        raise ValueError("Pre-conciliacao GNRE invalida")
    linhas = [
        "GNRE - CONCILIACAO ASSISTIDA | SOMENTE LEITURA",
        f"CNPJ {preview['cnpj_empresa']} | {preview['competencia']}",
        f"Guias conciliadas: {preview['quantidade_conciliadas']} | "
        f"UFs com guia: {len(preview['por_uf'])}",
        f"Vinculos por numero NF-e sem chave na GNRE: "
        f"{preview.get('quantidade_vinculo_por_numero', 0)} (validado com XML)",
        f"Guias em revisao (NAO importar E316): {preview['quantidade_em_revisao']}",
        f"NF-e na triagem sem guia vinculada: {preview['quantidade_nfe_sem_guia']}",
    ]
    for uf, r in preview["por_uf"].items():
        linhas.append(
            f"{uf}: {r['quantidade']} guia(s); "
            f"DIFAL R$ {str(r['total_difal']).replace('.', ',')}; "
            f"FCP R$ {str(r['total_fcp']).replace('.', ',')}"
        )
    linhas.extend((
        "",
        "NAO cria E316, NAO altera E310, E110, C/D nem a origem XML.",
        "Conferir guias e obrigações faltantes, codigos COD_OR/COD_REC por UF",
        "e vencimentos antes de documentar E316. Guia nao comprova pagamento.",
        "Nao assinar ou transmitir a EFD parcial.",
    ))
    return "\n".join(linhas)
