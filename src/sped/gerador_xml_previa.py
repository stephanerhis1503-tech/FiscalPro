"""Previa fiscal assistida por XMLs para EFD ICMS/IPI, SEM gerar SPED TXT.

Os campos sao candidatos de escrituracao na otica da filial, nao um arquivo
validado. Nao calcula saldos, credito de transferencia nem imposto a pagar.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Iterable, Mapping
from zipfile import ZipFile
import json
import xml.etree.ElementTree as ET

from src.sped.gerador_xml_inventario import (
    DocumentoXML, InventarioXML, inventariar_xmls, _sem_namespace, _campo,
)
from src.sped.gerador_xml_cte import PreviaCTe, criar_previa_cte, conciliar_ctes_nfes
from src.sped.gerador_xml_credito_cte import analisar_credito_cte, resumir_creditos_cte
from src.sped.gerador_xml_difal import triar_difal_nfe, resumir_difal_nfe
from src.sped.gerador_xml_frete_ml import extrair_ids_envio_nfe
from src.sped.gerador_xml_cancelamento_cte import (
    validar_cancelamentos_cte, aplicar_cancelamentos_cte,
)

CENTAVO = Decimal("0.01")

# Dois primeiros digitos do codigo IBGE de municipio por UF.
_IBGE_POR_UF = {
    "RO": "11", "AC": "12", "AM": "13", "RR": "14", "PA": "15",
    "AP": "16", "TO": "17", "MA": "21", "PI": "22", "CE": "23",
    "RN": "24", "PB": "25", "PE": "26", "AL": "27", "SE": "28",
    "BA": "29", "MG": "31", "ES": "32", "RJ": "33", "SP": "35",
    "PR": "41", "SC": "42", "RS": "43", "MS": "50", "MT": "51",
    "GO": "52", "DF": "53",
}


def _completar_cod_pais_brasil_0150(participante: dict[str, str]) -> bool:
    """Preenche 1058 apenas quando identificador nacional, municipio e UF coincidem.

    Cotejo destinado ao 0150 preliminar, com trilha no resumo. Nao altera XML.
    Nao atribui pais se houver informacao conflitante ou insuficiente.
    """
    if participante.get("COD_PAIS"):
        return False
    cnpj = str(participante.get("CNPJ") or "")
    cpf = str(participante.get("CPF") or "")
    ibge = str(participante.get("COD_MUN") or "")
    uf = str(participante.get("UF_CONFERENCIA") or "")
    identificador_nacional = (
        (len(cnpj) == 14 and cnpj.isdecimal())
        or (len(cpf) == 11 and cpf.isdecimal())
    )
    if (
        identificador_nacional
        and len(ibge) == 7 and ibge.isdecimal()
        and _IBGE_POR_UF.get(uf) == ibge[:2]
    ):
        participante["COD_PAIS"] = "1058"
        return True
    return False


def _valor(texto: str) -> Decimal:
    try:
        return Decimal(texto or "0")
    except InvalidOperation as exc:
        raise ValueError(f"Valor monetario invalido no XML: {texto!r}") from exc


def _moeda(valor: Decimal) -> str:
    return str(valor.quantize(CENTAVO))


def _data_sped(data_iso: str) -> str:
    return datetime.fromisoformat(data_iso[:10]).strftime("%d%m%Y")


def _origem_bytes(origem: str) -> bytes:
    """Abre o XML de origem sem extrair arquivos ZIP em disco."""
    if "!" in origem:
        zip_name, nome_interno = origem.split("!", 1)
        if zip_name.lower().endswith(".zip"):
            with ZipFile(zip_name) as pacote:
                return pacote.read(nome_interno)
    return Path(origem).read_bytes()


def _parte(inf: ET.Element, nome: str) -> ET.Element | None:
    return inf.find(nome)


def _participante(no: ET.Element | None) -> dict[str, str]:
    if no is None:
        return {}
    endereco = no.find("enderEmit")
    if endereco is None:
        endereco = no.find("enderDest")
    cnpj = _campo(no, "CNPJ")
    cpf = _campo(no, "CPF")
    return {
        "COD_PART": cnpj or cpf,
        "NOME": _campo(no, "xNome"),
        "COD_PAIS": _campo(endereco, "cPais"),
        "CNPJ": cnpj,
        "CPF": cpf,
        "IE": _campo(no, "IE"),
        "COD_MUN": _campo(endereco, "cMun"),
        "UF_CONFERENCIA": _campo(endereco, "UF"),
        # Endereco fiscal somente quando informado no XML do participante.
        "END": _campo(endereco, "xLgr"),
        "NUM": _campo(endereco, "nro"),
        "COMPL": _campo(endereco, "xCpl"),
        "BAIRRO": _campo(endereco, "xBairro"),
    }


def _indicadores_c100_xml(inf: ET.Element) -> dict[str, str]:
    """Aproveita apenas indicadores explicitamente presentes na NF-e.

    modFrete tem a mesma tabela do C100 desde 2018. indPag=0/1 so
    identifica vista/prazo quando existe e e uniforme nos pagamentos.
    tPag identifica o meio de pagamento, nao a condicao vista/prazo.
    """
    modalidade = _campo(inf, "transp/modFrete")
    frete = modalidade if modalidade in {"0", "1", "2", "3", "4", "9"} else ""
    indicadores = [
        (no.text or "").strip()
        for no in inf.findall("pag/detPag/indPag")
    ]
    # Algumas NF-e antigas usavam indPag diretamente dentro de pag.
    if not indicadores:
        indicadores = [
            (no.text or "").strip() for no in inf.findall("pag/indPag")
        ]
    pagamento = indicadores[0] if indicadores and all(
        valor == indicadores[0] for valor in indicadores
    ) and indicadores[0] in {"0", "1"} else ""
    # A NF-e declara expressamente "sem pagamento" (tPag=90).
    # Esse caso prevalece sobre indicador vista/prazo inconsistente.
    meios = [(no.text or "").strip() for no in inf.findall("pag/detPag/tPag")]
    if meios and all(meio == "90" for meio in meios):
        # Desde 07/2012, o C100 usa 2 (Outros) para sem pagamento.
        # 9 e codigo historico e foi rejeitado no PVA de 11/2026.
        pagamento = "2"
    elif "90" in meios:
        pagamento = ""  # Pagamento misto: nao inferir modalidade fiscal.
    return {"IND_FRT": frete, "IND_PGTO": pagamento}


def _imposto_item(det: ET.Element) -> dict[str, str]:
    icms = det.find("imposto/ICMS")
    ic = next(iter(icms), None) if icms is not None else None
    orig = _campo(ic, "orig")
    cst = _campo(ic, "CST") or _campo(ic, "CSOSN")
    cst_completo = (orig + cst) if orig and cst else ""
    return {
        "CST_ICMS": cst_completo,
        "ALIQ_ICMS": _campo(ic, "pICMS") or "0",
        "VL_BC_ICMS": _campo(ic, "vBC") or "0",
        "VL_ICMS": _campo(ic, "vICMS") or "0",
        "VL_BC_ICMS_ST": _campo(ic, "vBCST") or "0",
        "VL_ICMS_ST": _campo(ic, "vICMSST") or "0",
        "VL_IPI": _campo(det, "imposto/IPI/IPITrib/vIPI") or "0",
    }


@dataclass
class DocumentoPrevia:
    chave: str
    origem: str
    c100: dict[str, str]
    c170: list[dict[str, str]] = field(default_factory=list)
    c190: list[dict[str, str]] = field(default_factory=list)
    c101_candidato: dict[str, str] | None = None
    alertas: list[str] = field(default_factory=list)
    referencias_nfe: list[str] = field(default_factory=list)
    ids_envio_ml: list[str] = field(default_factory=list)
    codigos_itens_xml: list[str] = field(default_factory=list)
    descricoes_itens_xml: list[str] = field(default_factory=list)


@dataclass
class PreviaSpedXML:
    cnpj: str
    competencia: str
    uf: str
    inventario: InventarioXML
    participantes_0150: list[dict[str, str]] = field(default_factory=list)
    unidades_0190: list[dict[str, str]] = field(default_factory=list)
    produtos_0200: list[dict[str, str]] = field(default_factory=list)
    tipos_item_confirmados: dict[str, dict[str, str]] = field(default_factory=dict)
    reaproveitamento_0200: dict[str, object] = field(default_factory=dict)
    diagnostico_catalogo: dict[str, object] = field(default_factory=dict)
    descricoes_unidades_confirmadas: dict[str, str] = field(default_factory=dict)
    conferencia_catalogo_olist: dict[str, object] = field(default_factory=dict)
    documentos: list[DocumentoPrevia] = field(default_factory=list)
    transportes_d100: list[PreviaCTe] = field(default_factory=list)
    conciliacao_cte: dict[str, object] = field(default_factory=dict)
    triagem_creditos_cte: list[dict[str, object]] = field(default_factory=list)
    resumo_creditos_cte: dict[str, object] = field(default_factory=dict)
    memoria_pre_apuracao_e110: dict[str, object] = field(default_factory=dict)
    triagem_difal_nfe: list[dict[str, object]] = field(default_factory=list)
    resumo_difal_nfe: dict[str, object] = field(default_factory=dict)
    conciliacao_frete_ml: dict[str, object] = field(default_factory=dict)
    custeio_frete_cte_declarado: dict[str, str] = field(default_factory=dict)
    resumo: dict[str, object] = field(default_factory=dict)
    pendencias: list[str] = field(default_factory=list)
    confirmacoes_apuracao: dict[str, object] = field(default_factory=dict)
    confirmacoes_bloco_e: dict[str, object] = field(default_factory=dict)
    confirmacoes_difal_por_uf: dict[str, object] = field(default_factory=dict)
    confirmacoes_aplicabilidade: dict[str, object] = field(default_factory=dict)
    correcoes_cde_documentadas: dict[str, object] = field(default_factory=dict)
    cancelamentos_cte_documentados: dict[str, object] = field(default_factory=dict)
    diagnostico_fechamento: dict[str, object] = field(default_factory=dict)
    cadastro_preliminar: dict[str, object] = field(default_factory=dict)

    @property
    def apto_gerar_txt(self) -> bool:
        # Nao habilitar ate implementar todos os blocos, apuracao e PVA.
        return False

    def salvar_json(self, destino: str | Path) -> Path:
        arquivo = Path(destino)
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(
            json.dumps({
                "tipo": "PREVIA_NAO_TRANSMITIR",
                "cnpj": self.cnpj,
                "competencia": self.competencia,
                "uf": self.uf,
                "apto_gerar_txt": self.apto_gerar_txt,
                "participantes_0150": self.participantes_0150,
                "unidades_0190": self.unidades_0190,
                "produtos_0200": self.produtos_0200,
                "tipos_item_confirmados": self.tipos_item_confirmados,
                "reaproveitamento_0200": self.reaproveitamento_0200,
                "diagnostico_catalogo": self.diagnostico_catalogo,
                "descricoes_unidades_confirmadas": self.descricoes_unidades_confirmadas,
                "conferencia_catalogo_olist": self.conferencia_catalogo_olist,
                "documentos": [asdict(d) for d in self.documentos],
                "eventos_cancelamento": list(self.inventario.eventos_cancelamento),
                "transportes_d100": [asdict(d) for d in self.transportes_d100],
                "conciliacao_cte": self.conciliacao_cte,
                "triagem_creditos_cte": self.triagem_creditos_cte,
                "resumo_creditos_cte": self.resumo_creditos_cte,
                "memoria_pre_apuracao_e110": self.memoria_pre_apuracao_e110,
                "triagem_difal_nfe": self.triagem_difal_nfe,
                "resumo_difal_nfe": self.resumo_difal_nfe,
                "conciliacao_frete_ml": self.conciliacao_frete_ml,
                "custeio_frete_cte_declarado": self.custeio_frete_cte_declarado,
                "resumo": self.resumo,
                "pendencias": self.pendencias,
                "confirmacoes_apuracao": self.confirmacoes_apuracao,
                "confirmacoes_bloco_e": self.confirmacoes_bloco_e,
                "confirmacoes_difal_por_uf": self.confirmacoes_difal_por_uf,
                "confirmacoes_aplicabilidade": self.confirmacoes_aplicabilidade,
                "correcoes_cde_documentadas": self.correcoes_cde_documentadas,
                "cancelamentos_cte_documentados": self.cancelamentos_cte_documentados,
                "diagnostico_fechamento": self.diagnostico_fechamento,
                "cadastro_preliminar": self.cadastro_preliminar,
            }, indent=2, ensure_ascii=False), encoding="utf-8",
        )
        return arquivo


def montar_previa_sped_xml(
    caminhos: Iterable[str | Path],
    cnpj_empresa: str,
    competencia: str,
    uf_estabelecimento: str,
    datas_entrada_confirmadas: Mapping[str, str] | None = None,
    creditos_cte_classificados: Mapping[str, str] | None = None,
    custeio_frete_cte_declarado: Mapping[str, str] | None = None,
    cancelamentos_cte_documentados: Mapping[str, object] | None = None,
) -> PreviaSpedXML:
    """Monta memoria preliminar C100/C170/C190 e cadastros para conferencia.

    NF-e propria nao recebe C170 por padrao. Nas entradas de terceiros, o C170
    e construido com codigos de item e CFOP sob a otica do destinatario.
    """
    inventario = inventariar_xmls(
        caminhos, cnpj_empresa, competencia,
        uf_estabelecimento=uf_estabelecimento,
        datas_entrada_confirmadas=datas_entrada_confirmadas,
    )
    previa = PreviaSpedXML(
        inventario.cnpj_empresa, competencia, inventario.uf_estabelecimento,
        inventario, pendencias=list(inventario.pendencias),
    )
    previa.cancelamentos_cte_documentados = validar_cancelamentos_cte(
        cnpj=previa.cnpj, competencia=previa.competencia,
        declaracoes=cancelamentos_cte_documentados,
    )
    participantes: dict[str, dict[str, str]] = {}
    unidades: dict[str, dict[str, str]] = {}
    produtos: dict[str, dict[str, str]] = {}
    total_saidas = Decimal("0")
    total_entradas = Decimal("0")
    icms_saidas = Decimal("0")
    icms_entradas_documentado = Decimal("0")
    cfop_resumo: dict[str, dict[str, object]] = defaultdict(
        lambda: {"quantidade_itens": 0, "valor_mercadorias": Decimal("0"), "icms_destacado": Decimal("0")}
    )
    transferencias = 0

    for doc in inventario.documentos:
        if doc.modelo == "57":
            try:
                transporte = criar_previa_cte(
                    doc,
                    (creditos_cte_classificados or {}).get(doc.chave, "NAO_CLASSIFICADO"),
                )
                previa.transportes_d100.append(transporte)
                prestador = transporte.prestador_0150
                if prestador.get("COD_PART"):
                    participantes[prestador["COD_PART"]] = prestador
                for aviso in transporte.observacoes:
                    previa.pendencias.append(f"{doc.chave}: {aviso}")
            except (ET.ParseError, OSError, ValueError, KeyError) as exc:
                previa.pendencias.append(f"{doc.chave}: falha na previa CT-e: {exc}")
            continue
        if doc.modelo != "55":
            previa.pendencias.append(
                f"{doc.chave}: modelo {doc.modelo} ainda sem detalhamento nesta previa; revisar"
            )
            continue
        try:
            raiz = _sem_namespace(ET.fromstring(_origem_bytes(doc.origem)))
            inf = raiz.find(".//infNFe")
            if inf is None:
                raise ValueError("infNFe ausente")
            ide = _parte(inf, "ide")
            emissor = _parte(inf, "emit")
            destinatario = _parte(inf, "dest")
            # Para NF-e propria de entrada, o participante e a contraparte (destinatario).
            participante = _participante(
                destinatario if doc.emitente == inventario.cnpj_empresa
                else emissor if doc.direcao == "ENTRADA" else destinatario
            )
            cod_part = participante.get("COD_PART", "")
            if not cod_part:
                previa.pendencias.append(f"{doc.chave}: participante sem CPF/CNPJ")
            else:
                participantes[cod_part] = participante

            total = _parte(inf, "total/ICMSTot")
            if total is None:
                raise ValueError("ICMSTot ausente")
            entrada = doc.direcao == "ENTRADA"
            if doc.situacao == "CANCELADA_SEFAZ":
                # Cancelamento homologado por evento do proprio CNPJ/mes:
                # C100 COD_SIT 02 sem valores, C101, C170 ou C190.
                # Preservar o evento como evidencia sem gerar debito.
                if not doc.evento_cancelamento:
                    raise ValueError("NF-e cancelada sem evento de suporte")
                cancelada = DocumentoPrevia(
                    doc.chave, doc.origem,
                    {
                        "REG": "C100",
                        "IND_OPER": "0" if entrada else "1",
                        "IND_EMIT": "0", "COD_MOD": "55", "COD_SIT": "02",
                        "SER": doc.serie, "NUM_DOC": doc.numero,
                        "CHV_NFE": doc.chave,
                    },
                    alertas=[
                        "NF-e CANCELADA_SEFAZ: evento registrado em "
                        + doc.evento_cancelamento["data_registro"]
                        + " protocolo " + doc.evento_cancelamento["numero_protocolo"]
                        + "; C100 02 sem valores/filhos e sem debito ICMS."
                    ],
                )
                previa.documentos.append(cancelada)
                previa.pendencias.append(
                    f"{doc.chave}: cancelamento SEFAZ confirmado; "
                    "conferir CT-e, venda ML, E110 e referencias do PVA"
                )
                continue
            documento_difal = None
            if not entrada:
                dest_uf = _campo(destinatario, "enderDest/UF").upper()
                total_difal = inf.find("total/ICMSTot")
                documento_difal = triar_difal_nfe(
                    chave=doc.chave, numero=doc.numero, direcao=doc.direcao,
                    uf_emitente=previa.uf,
                    uf_destino=dest_uf,
                    ind_final=_campo(ide, "indFinal"),
                    # indIEDest pertence ao grupo dest da NF-e (MOC 7.0, E16a).
                    # Nao inferir do CPF, da UF ou dos valores do DIFAL.
                    ind_ie_dest=_campo(destinatario, "indIEDest"),
                    id_dest=_campo(ide, "idDest"),
                    valores_total_xml={
                        chave: _campo(total_difal, chave)
                        for chave in ("vFCPUFDest", "vICMSUFDest", "vICMSUFRemet")
                    },
                    valores_itens_xml=[
                        {chave: _campo(det, "imposto/ICMSUFDest/" + chave)
                         for chave in ("vFCPUFDest", "vICMSUFDest", "vICMSUFRemet")}
                        for det in inf.findall("det")
                    ],
                )
                if documento_difal is not None:
                    previa.triagem_difal_nfe.append(documento_difal)
            # Retorno simbolico 2.907 na emissao propria: nao equivale
            # a uma compra, venda, movimentacao fisica ou credito.
            retorno_simbolico = (
                entrada and doc.emitente == inventario.cnpj_empresa
                and doc.tipo_nf == "0"
                and all(_campo(item, "prod/CFOP") == "2907" for item in inf.findall("det"))
                and bool(inf.findall("det"))
            )
            v_nf = _valor(_campo(total, "vNF"))
            v_icms = _valor(_campo(total, "vICMS"))
            if entrada:
                total_entradas += v_nf
                icms_entradas_documentado += v_icms
            else:
                total_saidas += v_nf
                icms_saidas += v_icms

            # O inventario pode sinalizar DATA DE ENTRADA pendente mesmo
            # quando o protocolo de autorizacao NF-e ja foi comprovado.
            # Essa pendencia afeta DT_E_S, nao o COD_SIT da nota regular.
            # Uma NF-e sem protocolo/autorizacao continua em REVISAR.
            autorizada_xml = doc.situacao in {
                "AUTORIZADA", "AUTORIZADA_DEVOLUCAO",
                "REVISAR_DIA_ENTRADA", "REVISAR_DATA_ENTRADA",
            }
            c100 = {
                "REG": "C100", "IND_OPER": "0" if entrada else "1",
                "IND_EMIT": "0" if doc.emitente == inventario.cnpj_empresa else "1",
                "COD_PART": cod_part, "COD_MOD": doc.modelo,
                "COD_SIT": "00" if autorizada_xml else "REVISAR",
                "SER": doc.serie, "NUM_DOC": doc.numero, "CHV_NFE": doc.chave,
                "DT_DOC": _data_sped(doc.emissao),
                "DT_E_S": _data_sped(doc.data_entrada_efetiva) if entrada and doc.data_entrada_efetiva else (
                    _data_sped(_campo(ide, "dhSaiEnt")) if not entrada and _campo(ide, "dhSaiEnt") else ""
                ),
                **_indicadores_c100_xml(inf),
                "VL_DOC": _moeda(v_nf),
                "VL_DESC": _moeda(_valor(_campo(total, "vDesc"))),
                "VL_MERC": _moeda(_valor(_campo(total, "vProd"))),
                "VL_BC_ICMS": _moeda(_valor(_campo(total, "vBC"))),
                "VL_ICMS": _moeda(v_icms),
                "VL_BC_ICMS_ST": _moeda(_valor(_campo(total, "vBCST"))),
                "VL_ICMS_ST": _moeda(_valor(_campo(total, "vST"))),
                "VL_IPI": _moeda(_valor(_campo(total, "vIPI"))),
                "VL_PIS": _moeda(_valor(_campo(total, "vPIS"))),
                "VL_COFINS": _moeda(_valor(_campo(total, "vCOFINS"))),
            }
            registro = DocumentoPrevia(doc.chave, doc.origem, c100)
            if not entrada:
                registro.ids_envio_ml = extrair_ids_envio_nfe(inf)
                registro.codigos_itens_xml = sorted({
                    _campo(item, "prod/cProd") for item in inf.findall("det")
                    if _campo(item, "prod/cProd")
                })
                registro.descricoes_itens_xml = sorted({
                    _campo(item, "prod/xProd") for item in inf.findall("det")
                    if _campo(item, "prod/xProd")
                })
            # Registro C101 documental candidato, jamais apuracao E300/E310.
            # Dados vieram da triagem e dos campos totais do XML, nao de
            # estimativas ou do ICMS proprio apurado no C190/E110.
            if documento_difal is not None and documento_difal.get("c101_candidato"):
                registro.c101_candidato = dict(documento_difal["c101_candidato"])
            if ide is not None:
                registro.referencias_nfe = sorted({
                    referencia.text.strip()
                    for referencia in ide.findall("NFref/refNFe")
                    if referencia.text and len(referencia.text.strip()) == 44
                    and referencia.text.strip().isdigit()
                })
            if retorno_simbolico:
                registro.alertas.append(
                    "RETORNO_SIMBOLICO_2907: NF-e propria de entrada do "
                    "operador logistico. Conferir regime especial, vinculo "
                    "com venda, data de entrada e escrituracao; sem compra, "
                    "credito ou movimentacao fisica automatica."
                )
            if entrada and not doc.data_entrada_efetiva:
                registro.alertas.append("Data efetiva de entrada sem confirmacao; C100 incompleto")
            if not autorizada_xml:
                registro.alertas.append(
                    f"Autorizacao ou situacao fiscal do documento exige revisao: {doc.situacao}"
                )
            if registro.referencias_nfe:
                registro.alertas.append(
                    "NF-e referenciada: conferir natureza da operacao e documento relacionado"
                )

            agrupado: dict[tuple[str, str, str], dict[str, Decimal]] = defaultdict(
                lambda: defaultdict(lambda: Decimal("0"))
            )
            itens_valor = Decimal("0")
            itens_icms = Decimal("0")
            for idx, det in enumerate(inf.findall("det"), 1):
                prod = _parte(det, "prod")
                imp = _imposto_item(det)
                cod_prod = _campo(prod, "cProd")
                cfop_origem = _campo(prod, "CFOP")
                cfop = "2152" if entrada and doc.cfop_entrada_sugerido == "2152" and cfop_origem == "6152" else cfop_origem
                cst = imp["CST_ICMS"]
                aliquota = imp["ALIQ_ICMS"].rstrip("0").rstrip(".") or "0"
                valor_merc = _valor(_campo(prod, "vProd"))
                valor_desc = _valor(_campo(prod, "vDesc"))
                valor_opr = (
                    valor_merc - valor_desc + _valor(_campo(prod, "vFrete"))
                    + _valor(_campo(prod, "vSeg")) + _valor(_campo(prod, "vOutro"))
                    + _valor(_campo(prod, "vIPI")) + _valor(_campo(prod, "vST"))
                )
                valor_icms_item = _valor(imp["VL_ICMS"])
                itens_valor += valor_merc
                itens_icms += valor_icms_item
                grupo = agrupado[(cst, cfop, aliquota)]
                grupo["VL_OPR"] += valor_opr
                grupo["VL_BC_ICMS"] += _valor(imp["VL_BC_ICMS"])
                grupo["VL_ICMS"] += valor_icms_item
                grupo["VL_BC_ICMS_ST"] += _valor(imp["VL_BC_ICMS_ST"])
                grupo["VL_ICMS_ST"] += _valor(imp["VL_ICMS_ST"])
                grupo["VL_IPI"] += _valor(imp["VL_IPI"])
                cfop_resumo[cfop]["quantidade_itens"] += 1
                cfop_resumo[cfop]["valor_mercadorias"] += valor_merc
                cfop_resumo[cfop]["icms_destacado"] += valor_icms_item
                if not cst or not cfop:
                    registro.alertas.append(f"Item {idx}: sem CST ou CFOP")
                if entrada:
                    if not cod_prod:
                        registro.alertas.append(f"Item {idx}: codigo do produto ausente")
                    unidade = _campo(prod, "uCom")
                    if unidade:
                        unidades.setdefault(unidade, {"REG": "0190", "UNID": unidade, "DESCR": "REVISAR"})
                    if cod_prod and cod_prod not in produtos:
                        produtos[cod_prod] = {
                            "REG": "0200", "COD_ITEM": cod_prod,
                            "DESCR_ITEM": _campo(prod, "xProd"),
                            "COD_BARRA": _campo(prod, "cEAN"),
                            "UNID_INV": unidade,
                            "TIPO_ITEM": "REVISAR",
                            "COD_NCM": _campo(prod, "NCM"),
                            "CEST": _campo(prod, "CEST"),
                        }
                    registro.c170.append({
                        "REG": "C170", "NUM_ITEM": det.get("nItem", str(idx)),
                        "COD_ITEM": cod_prod, "QTD": _campo(prod, "qCom"),
                        "UNID": unidade, "VL_ITEM": _moeda(valor_merc),
                        "VL_DESC": _moeda(valor_desc), "IND_MOV": "1" if retorno_simbolico else "0",
                        "CST_ICMS": cst, "CFOP": cfop,
                        "ALIQ_ICMS": aliquota,
                        "VL_BC_ICMS": _moeda(_valor(imp["VL_BC_ICMS"])),
                        "VL_ICMS": _moeda(valor_icms_item),
                        "VL_BC_ICMS_ST": _moeda(_valor(imp["VL_BC_ICMS_ST"])),
                        "VL_ICMS_ST": _moeda(_valor(imp["VL_ICMS_ST"])),
                        "VL_IPI": _moeda(_valor(imp["VL_IPI"])),
                    })
            for (cst, cfop, aliquota), g in sorted(agrupado.items()):
                registro.c190.append({
                    "REG": "C190", "CST_ICMS": cst, "CFOP": cfop,
                    "ALIQ_ICMS": aliquota,
                    **{campo: _moeda(g[campo]) for campo in (
                        "VL_OPR", "VL_BC_ICMS", "VL_ICMS",
                        "VL_BC_ICMS_ST", "VL_ICMS_ST", "VL_IPI",
                    )},
                    # Reducao de BC nao se aplica a CST 000 (tributacao
                    # integral) nem 041 (nao tributada). Para demais CST,
                    # nao presumir zero: conferir reducao nos XMLs/legislacao.
                    "VL_RED_BC": "0.00" if cst in {"000", "041"} else "REVISAR_RED_BC",
                })
            if abs(itens_valor - _valor(_campo(total, "vProd"))) > CENTAVO:
                registro.alertas.append("Total de mercadorias diverge da soma dos itens")
            if abs(itens_icms - v_icms) > CENTAVO:
                registro.alertas.append("ICMS total diverge da soma dos itens")
            if entrada and any(cfop == "2152" for _, cfop, _ in agrupado):
                transferencias += 1
                registro.alertas.append(
                    "Transferencia entre estabelecimentos: CFOP 2152 e creditos "
                    "exigem revisao sob Convenio ICMS 109/2024; nao apropriar automaticamente"
                )
                if v_icms == 0:
                    registro.alertas.append("ICMS zerado na NF: revisar transferencia obrigatoria de credito")
            for alerta in registro.alertas:
                previa.pendencias.append(f"{doc.chave}: {alerta}")
            previa.documentos.append(registro)
        except (ET.ParseError, OSError, ValueError, KeyError) as exc:
            previa.pendencias.append(f"{doc.chave}: nao foi possivel montar previa: {exc}")

    # Notas referenciadas podem pertencer a outro periodo ou arquivo. A ausencia
    # no lote nunca prova falta de escrituracao, mas requer conciliacao.
    chaves_no_lote = {doc.chave for doc in inventario.documentos}
    referencias_ausentes = sorted({
        chave
        for registro in previa.documentos
        for chave in registro.referencias_nfe
        if chave not in chaves_no_lote
    })
    for chave in referencias_ausentes:
        previa.pendencias.append(
            f"NF-e referenciada fora do lote: {chave}; verificar natureza/periodo e escritura"
        )

    previa.resumo_difal_nfe = resumir_difal_nfe(previa.triagem_difal_nfe)
    previa.conciliacao_cte = conciliar_ctes_nfes(inventario.documentos, previa.transportes_d100)
    documentos_cte = {doc.chave: doc for doc in inventario.documentos if doc.modelo == "57"}
    analises_credito = [
        analisar_credito_cte(
            cte, documentos_cte[cte.chave], previa.documentos, inventario.cnpj_empresa,
            (custeio_frete_cte_declarado or {}).get(cte.chave, "NAO_INFORMADO"),
        )
        for cte in previa.transportes_d100 if cte.chave in documentos_cte
    ]
    if previa.cancelamentos_cte_documentados["itens"]:
        # Valida identidade e ancoras contra os XMLs atuais. A previa bruta
        # permanece intacta para preservar as correcoes C/D ja documentadas.
        _, cancelamentos = aplicar_cancelamentos_cte({
            "cnpj": previa.cnpj, "competencia": previa.competencia,
            "transportes_d100": [asdict(cte) for cte in previa.transportes_d100],
            "cancelamentos_cte_documentados": previa.cancelamentos_cte_documentados,
        })
        por_chave_cancelada = {item["chave"]: item for item in cancelamentos["aplicadas"]}
        for analise in analises_credito:
            evidencia = por_chave_cancelada.get(analise.chave)
            if evidencia:
                analise.situacao = "CANCELADO_DOCUMENTADO"
                analise.credito_potencial = None
                analise.verificacoes_pendentes.clear()
                analise.impedimentos_ou_alertas = [
                    "Cancelamento do proprio CT-e comprovado em consulta: "
                    "D100 cancelado, sem valores e sem D190."
                ]
                analise.informacoes_declaradas.append(evidencia["referencia"])
    previa.triagem_creditos_cte = [analise.como_dict() for analise in analises_credito]
    previa.resumo_creditos_cte = resumir_creditos_cte(analises_credito)
    previa.custeio_frete_cte_declarado = {
        c.chave: (custeio_frete_cte_declarado or {}).get(c.chave, "NAO_INFORMADO")
        for c in previa.transportes_d100
    }
    for chave in previa.conciliacao_cte["nfes_sem_cte_correspondente_no_lote"]:
        if previa.transportes_d100:
            previa.pendencias.append(
                f"NF-e de saida {chave} sem CT-e correspondente no lote; confirmar frete/operador logistico"
            )
    for chave in previa.conciliacao_cte["nfes_referenciadas_no_cte_fora_lote"]:
        previa.pendencias.append(f"CT-e referencia NF-e fora do lote: {chave}")
    previa.participantes_0150 = sorted(participantes.values(), key=lambda r: r["COD_PART"])
    cod_pais_inferidos = [
        p["COD_PART"] for p in previa.participantes_0150
        if _completar_cod_pais_brasil_0150(p)
    ]
    previa.unidades_0190 = sorted(unidades.values(), key=lambda r: r["UNID"])
    previa.produtos_0200 = sorted(produtos.values(), key=lambda r: r["COD_ITEM"])
    previa.resumo = {
        "documentos_saida": sum(d.c100["IND_OPER"] == "1" for d in previa.documentos),
        "documentos_saida_validos": sum(
            d.c100["IND_OPER"] == "1" and d.c100["COD_SIT"] == "00"
            for d in previa.documentos
        ),
        "documentos_saida_cancelados": sum(
            d.c100["IND_OPER"] == "1" and d.c100["COD_SIT"] == "02"
            for d in previa.documentos
        ),
        "eventos_cancelamento_135": len(inventario.eventos_cancelamento),
        "documentos_entrada": sum(d.c100["IND_OPER"] == "0" for d in previa.documentos),
        "valor_saidas_xml": _moeda(total_saidas),
        "valor_entradas_xml": _moeda(total_entradas),
        "icms_destacado_saidas_xml": _moeda(icms_saidas),
        "icms_destacado_entradas_xml": _moeda(icms_entradas_documentado),
        "transferencias_entrada": transferencias,
        "cod_pais_0150_brasil_completados_por_ibge": sorted(cod_pais_inferidos),
        "qtd_cod_pais_0150_brasil_completados": len(cod_pais_inferidos),
        "nfe_referenciadas_fora_lote": referencias_ausentes,
        "quantidade_referencias_fora_lote": len(referencias_ausentes),
        "quantidades_por_registro_previa": {
            "0150": len(previa.participantes_0150),
            "0190": len(previa.unidades_0190),
            "0200": len(previa.produtos_0200),
            "C100": len(previa.documentos),
            "C101_CANDIDATO": sum(d.c101_candidato is not None for d in previa.documentos),
            "C170": sum(len(d.c170) for d in previa.documentos),
            "C190": sum(len(d.c190) for d in previa.documentos),
            "D100": len(previa.transportes_d100),
            "D190": sum(len(d.d190) for d in previa.transportes_d100),
        },
        "cfops": {
            k: {
                "quantidade_itens": v["quantidade_itens"],
                "valor_mercadorias": _moeda(v["valor_mercadorias"]),
                "icms_destacado": _moeda(v["icms_destacado"]),
            } for k, v in sorted(cfop_resumo.items())
        },
        "transportes_cte": previa.conciliacao_cte,
        "difal_fcp_documental": previa.resumo_difal_nfe,
        "triagem_creditos_cte": previa.resumo_creditos_cte,
        "tratamentos_credito_cte": {
            c.chave: c.tratamento_credito for c in previa.transportes_d100
        },
        "credito_aproveitavel": None,
        "saldo_credor_anterior": None,
        "icms_a_recolher": None,
    }
    previa.pendencias += [
        "REGISTROS EM PREVIA: dados para C100/C170/C190, 0150/0190/0200 nao substituem a EFD completa.",
        "Nao montar E110/E116 automaticamente: faltam saldos, ajustes, creditos e conferencias da apuracao.",
        "Conferir notas simbolicas do operador logistico/marketplace e documentos nao incluidos no ZIP.",
        "Conferir dados cadastrais, regime/perfil do estabelecimento, inventario e obrigacoes acessorias.",
    ]
    return previa

