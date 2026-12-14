"""Inventario documental para a futura geracao assistida da EFD ICMS/IPI.

Etapa 1: leitura/triagem. Nao produz arquivo SPED nem presume creditos fiscais.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterable, Mapping
import json
import re
import xml.etree.ElementTree as ET
from zipfile import ZipFile, BadZipFile


@dataclass
class DocumentoXML:
    chave: str
    modelo: str
    numero: str
    serie: str
    emissao: str
    emitente: str
    destinatario: str
    valor: str
    direcao: str
    situacao: str
    origem: str
    itens: int = 0
    uf_estabelecimento: str = ""
    cfops_documento: list[str] = field(default_factory=list)
    cfop_entrada_sugerido: str = ""
    competencia_entrada_confirmada: bool = False
    data_entrada_efetiva: str = ""
    tomador_cnpj: str = ""
    tomador_papel: str = ""
    uf_inicio_prestacao: str = ""
    uf_fim_prestacao: str = ""
    tipo_nf: str = ""  # tpNF do XML: 0=entrada, 1=saida; inclusive emissao propria
    evento_cancelamento: dict[str, str] = field(default_factory=dict)


@dataclass
class InventarioXML:
    cnpj_empresa: str
    competencia: str
    uf_estabelecimento: str = ""
    documentos: list[DocumentoXML] = field(default_factory=list)
    pendencias: list[str] = field(default_factory=list)
    duplicados: list[str] = field(default_factory=list)
    ignorados: list[str] = field(default_factory=list)
    eventos_cancelamento: list[dict[str, str]] = field(default_factory=list)

    @property
    def apto_gerar_sped(self) -> bool:
        # XMLs nao fornecem integralmente a EFD nem a apuracao fiscal.
        return False

    def salvar_json(self, destino: str | Path) -> Path:
        arquivo = Path(destino)
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(
            json.dumps(
                {
                    "cnpj_empresa": self.cnpj_empresa,
                    "competencia": self.competencia,
                    "uf_estabelecimento": self.uf_estabelecimento,
                    "documentos": [asdict(d) for d in self.documentos],
                    "pendencias": self.pendencias,
                    "duplicados": self.duplicados,
                    "ignorados": self.ignorados,
                    "eventos_cancelamento": self.eventos_cancelamento,
                    "apto_gerar_sped": self.apto_gerar_sped,
                },
                ensure_ascii=False, indent=2,
            ),
            encoding="utf-8",
        )
        return arquivo


def _campo(no: ET.Element | None, caminho: str) -> str:
    if no is None:
        return ""
    e = no.find(caminho)
    return (e.text or "").strip() if e is not None else ""


def _filho(no: ET.Element | None, nome: str) -> ET.Element | None:
    return no.find(nome) if no is not None else None


def _sem_namespace(raiz: ET.Element) -> ET.Element:
    # Remove somente namespaces dos nomes de elementos, preservando os atributos.
    for elemento in raiz.iter():
        if isinstance(elemento.tag, str):
            elemento.tag = elemento.tag.split("}", 1)[-1]
    return raiz


def _parse_documento(
    dados: bytes, origem: str, cnpj: str, competencia: str,
    uf_estabelecimento: str = "", entradas_confirmadas: frozenset[str] = frozenset(),
    datas_entrada_confirmadas: Mapping[str, str] | None = None,
) -> DocumentoXML | None:
    raiz = _sem_namespace(ET.fromstring(dados))
    # O CT-e pode carregar <infNFe> somente como referencia de carga.
    # Nunca confundir esse elemento com <NFe><infNFe> do documento principal.
    inf = raiz.find(".//CTe/infCte")
    transporte = inf is not None
    if inf is None:
        inf = raiz.find(".//NFe/infNFe")
    if inf is None:
        return None

    ide = _filho(inf, "ide")
    emit = _filho(inf, "emit")
    dest = _filho(inf, "dest")
    if dest is None:
        dest = _filho(inf, "destinatario")
    emitente = _campo(emit, "CNPJ") or _campo(emit, "CPF")
    destinatario = _campo(dest, "CNPJ") or _campo(dest, "CPF")
    emissao = _campo(ide, "dhEmi") or _campo(ide, "dEmi")
    numero = _campo(ide, "nNF") or _campo(ide, "nCT")
    modelo = _campo(ide, "mod")
    serie = _campo(ide, "serie")
    tipo_nf = "" if transporte else _campo(ide, "tpNF")
    if tipo_nf and tipo_nf not in {"0", "1"}:
        raise ValueError("tpNF da NF-e invalido; esperado 0 (entrada) ou 1 (saida)")
    chave = re.sub(r"\D", "", inf.get("Id", ""))[-44:]
    if not re.fullmatch(r"\d{44}", chave):
        raise ValueError("Chave de acesso ausente ou invalida")
    if modelo not in {"55", "65", "57"}:
        raise ValueError(f"Modelo nao suportado: {modelo or 'vazio'}")
    if transporte and modelo != "57":
        raise ValueError("Modelo incompativel com CT-e")
    if not transporte and modelo == "57":
        raise ValueError("Modelo incompativel com NF-e")
    if not emissao:
        raise ValueError("Data de emissao ausente")
    try:
        data = datetime.fromisoformat(emissao[:10])
    except ValueError as exc:
        raise ValueError("Data de emissao invalida") from exc
    tomador_cnpj = ""
    tomador_papel = ""
    uf_inicio = ""
    uf_fim = ""
    if transporte:
        # O destinatario da carga nao e necessariamente tomador do CT-e.
        papeis = {"0": "rem", "1": "exped", "2": "receb", "3": "dest"}
        tp_toma = _campo(ide, "toma3/toma")
        if tp_toma in papeis:
            tomador_papel = papeis[tp_toma]
            parte_tomadora = _filho(inf, tomador_papel)
            tomador_cnpj = _campo(parte_tomadora, "CNPJ") or _campo(parte_tomadora, "CPF")
            enderecos = {"rem": "enderReme", "exped": "enderExped", "receb": "enderReceb", "dest": "enderDest"}
            uf_xml = _campo(parte_tomadora, enderecos[tomador_papel] + "/UF")
        elif _campo(ide, "toma4/toma") == "4":
            tomador_papel = "toma4"
            tomador_cnpj = _campo(ide, "toma4/CNPJ") or _campo(ide, "toma4/CPF")
            uf_xml = _campo(ide, "toma4/enderToma/UF")
        else:
            raise ValueError("Tomador do CT-e ausente ou nao identificado (toma3/toma4)")
        uf_inicio = _campo(ide, "UFIni")
        uf_fim = _campo(ide, "UFFim")
        if emitente == cnpj:
            direcao = "SAIDA"
            uf_xml = _campo(emit, "enderEmit/UF")
        elif tomador_cnpj == cnpj:
            direcao = "ENTRADA"
        else:
            raise ValueError("CNPJ da empresa nao e o prestador nem o tomador do CT-e")
    elif emitente == cnpj:
        # NF-e de entrada emitida pelo proprio depositante, por exemplo
        # retorno simbolico de operador logistico (tpNF=0, CFOP 2.907).
        # A mera titularidade da emissao NAO prova que seja venda/saida.
        direcao = "ENTRADA" if tipo_nf == "0" else "SAIDA"
        uf_xml = _campo(emit, "enderEmit/UF")
    elif destinatario == cnpj:
        direcao = "ENTRADA"
        uf_xml = _campo(dest, "enderDest/UF")
    else:
        raise ValueError("CNPJ da empresa nao consta como emitente nem destinatario")
    if uf_estabelecimento and uf_xml and uf_xml != uf_estabelecimento:
        raise ValueError(f"UF do estabelecimento divergente: XML={uf_xml}, esperada={uf_estabelecimento}")

    # Na EFD, uma entrada pode ser escriturada no mes do recebimento,
    # mesmo quando o documento foi emitido em periodo anterior.
    # A data nao deve ser inferida a partir da emissao do XML.
    data_entrada_efetiva = ""
    if datas_entrada_confirmadas and chave in datas_entrada_confirmadas:
        if direcao != "ENTRADA":
            raise ValueError("Data de entrada informada para documento de saida")
        try:
            data_entrada = datetime.strptime(datas_entrada_confirmadas[chave], "%d/%m/%Y")
        except (ValueError, TypeError) as exc:
            raise ValueError("Data de entrada deve estar no formato DD/MM/AAAA") from exc
        if data_entrada.date() < data.date():
            raise ValueError("Data de entrada anterior a emissao")
        if data_entrada.strftime("%m/%Y") != competencia:
            raise ValueError(f"Data de entrada fora da competencia {competencia}")
        data_entrada_efetiva = data_entrada.strftime("%Y-%m-%d")

    inicio_mes = datetime.strptime("01/" + competencia, "%d/%m/%Y")
    if data.strftime("%m/%Y") != competencia:
        # Documento de entrada emitido antes do periodo exige revisao ou
        # confirmacao da data; uma emissao posterior ao periodo nao cabe aqui.
        if direcao != "ENTRADA" or data >= inicio_mes:
            raise ValueError(f"Documento de outra competencia ({data:%m/%Y})")

    prot = raiz.find(".//protCTe/infProt") if transporte else raiz.find(".//protNFe/infProt")
    status = _campo(prot, "cStat")
    if status and status not in {"100", "150"}:
        situacao = f"REVISAR_STATUS_{status}"
    elif not status:
        situacao = "REVISAR_SEM_PROTOCOLO"
    else:
        situacao = "AUTORIZADA"
    if direcao == "ENTRADA" and data < inicio_mes and not data_entrada_efetiva:
        # A confirmacao apenas do mes nao permite preencher DT_E_S.
        pendencia = "REVISAR_DIA_ENTRADA" if chave in entradas_confirmadas else "REVISAR_DATA_ENTRADA"
        situacao = pendencia if situacao == "AUTORIZADA" else situacao + "_" + pendencia
    if not transporte and _campo(ide, "finNFe") == "4":
        situacao += "_DEVOLUCAO"

    total = _campo(inf, "vPrest/vTPrest") if transporte else _campo(inf, "total/ICMSTot/vNF")
    cfops = (
        [_campo(ide, "CFOP")] if transporte and _campo(ide, "CFOP")
        else sorted({valor for item in inf.findall("det") if (valor := _campo(item, "prod/CFOP"))})
    )
    # Sugestao somente para transferencia interestadual para comercializacao.
    # O CFOP original 6152 permanece no XML; na entrada da filial o usual e 2152.
    cfop_entrada = (
        "2152" if direcao == "ENTRADA" and "6152" in cfops
        and emitente[:8] == destinatario[:8] and emitente != destinatario else ""
    )
    return DocumentoXML(
        chave=chave, modelo=modelo, numero=numero, serie=serie,
        emissao=emissao, emitente=emitente, destinatario=destinatario,
        valor=total, direcao=direcao, situacao=situacao,
        origem=origem, itens=len(inf.findall("det")),
        uf_estabelecimento=uf_xml, cfops_documento=cfops,
        cfop_entrada_sugerido=cfop_entrada,
        competencia_entrada_confirmada=(chave in entradas_confirmadas or bool(data_entrada_efetiva)),
        data_entrada_efetiva=data_entrada_efetiva,
        tomador_cnpj=tomador_cnpj, tomador_papel=tomador_papel,
        uf_inicio_prestacao=uf_inicio, uf_fim_prestacao=uf_fim,
        tipo_nf=tipo_nf,
    )


def _ler_evento_cancelamento(
    raiz: ET.Element, origem: str, *, cnpj: str, competencia: str,
) -> dict[str, str] | None:
    """Lê procEventoNFe de cancelamento com recibo SEFAZ (cStat 135).

    Nao valida criptograficamente a assinatura nem consulta a SEFAZ.
    Nao confunde carta de correcao, evento rejeitado ou outro CNPJ.
    """
    if raiz.tag.split("}")[-1] != "procEventoNFe":
        return None
    raiz = _sem_namespace(raiz)
    envio = raiz.find("evento/infEvento")
    retorno = raiz.find("retEvento/infEvento")
    if envio is None:
        raise ValueError("Evento NF-e sem pedido infEvento")
    tipo = _campo(envio, "tpEvento")
    if tipo != "110111":
        return None
    if retorno is None:
        raise ValueError("Cancelamento sem retEvento da SEFAZ; nao confirmar")
    chave = _campo(envio, "chNFe")
    if (not re.fullmatch(r"\d{44}", chave)
            or _campo(envio, "CNPJ") != cnpj or chave[6:20] != cnpj
            or _campo(retorno, "chNFe") != chave):
        raise ValueError("Cancelamento nao corresponde a chave/CNPJ da filial")
    if _campo(envio, "tpAmb") != "1" or _campo(retorno, "tpAmb") != "1":
        raise ValueError("Cancelamento fora de producao; nao confirmar")
    if (_campo(retorno, "tpEvento") != "110111"
            or _campo(retorno, "nSeqEvento") != _campo(envio, "nSeqEvento")
            or _campo(retorno, "cStat") != "135"):
        raise ValueError("Cancelamento sem status SEFAZ 135 para o mesmo evento")
    data_evento = _campo(envio, "dhEvento")
    data_retorno = _campo(retorno, "dhRegEvento")
    try:
        data = datetime.fromisoformat(data_evento)
        data_registro = datetime.fromisoformat(data_retorno)
    except ValueError as exc:
        raise ValueError("Data do cancelamento invalida") from exc
    if data.strftime("%m/%Y") != competencia or data_registro.strftime("%m/%Y") != competencia:
        raise ValueError(
            "Cancelamento fora da competencia: revisao extemporanea COD_SIT 03 necessaria"
        )
    protocolo = _campo(retorno, "nProt")
    if not re.fullmatch(r"\d{15}", protocolo):
        raise ValueError("Cancelamento sem protocolo de retorno valido")
    seq = _campo(envio, "nSeqEvento")
    if not re.fullmatch(r"\d{1,2}", seq) or envio.get("Id") != (
        "ID110111" + chave + seq.zfill(2)
    ):
        raise ValueError("Identidade do evento de cancelamento divergente")
    return {
        "chave": chave, "cnpj": cnpj, "numero_protocolo": protocolo,
        "data_evento": data_evento, "data_registro": data_retorno,
        "codigo_status": "135", "tipo_evento": "110111", "origem": origem,
    }


def inventariar_xmls(
    caminhos: Iterable[str | Path], cnpj_empresa: str, competencia: str,
    uf_estabelecimento: str = "", entradas_confirmadas: Iterable[str] = (),
    datas_entrada_confirmadas: Mapping[str, str] | None = None,
) -> InventarioXML:
    """Processa XMLs, diretorios recursivos e ZIPs sem descompactar em disco.

    O controle por chave impede dupla escrituracao; conflito entre conteudos
    da mesma chave exige revisao. A saida e somente um inventario de triagem.
    """
    cnpj = re.sub(r"\D", "", cnpj_empresa)
    if len(cnpj) != 14:
        raise ValueError("Informe o CNPJ da empresa com 14 digitos")
    if not re.fullmatch(r"(0[1-9]|1[0-2])/\d{4}", competencia):
        raise ValueError("Competencia deve estar no formato MM/AAAA")
    uf = uf_estabelecimento.strip().upper()
    if uf and not re.fullmatch(r"[A-Z]{2}", uf):
        raise ValueError("UF do estabelecimento deve ter duas letras")
    chaves_confirmadas = frozenset(entradas_confirmadas)
    resultado = InventarioXML(cnpj, competencia, uf_estabelecimento=uf)
    vistos: dict[str, bytes] = {}
    cancelamentos: dict[str, dict[str, str]] = {}
    cancelamentos_conflitantes: set[str] = set()

    def consumir(nome: str, conteudo: bytes) -> None:
        try:
            evento = _ler_evento_cancelamento(
                ET.fromstring(conteudo), nome, cnpj=cnpj, competencia=competencia,
            )
            if evento is not None:
                chave = evento["chave"]
                anterior = cancelamentos.get(chave)
                if anterior is not None and anterior["numero_protocolo"] != evento["numero_protocolo"]:
                    cancelamentos_conflitantes.add(chave)
                    resultado.pendencias.append(
                        f"{chave}: dois protocolos de cancelamento diferentes; revisar"
                    )
                elif anterior is None:
                    cancelamentos[chave] = evento
                else:
                    resultado.duplicados.append(f"Evento de cancelamento repetido: {chave}")
                return
            doc = _parse_documento(
                conteudo, nome, cnpj, competencia, uf,
                chaves_confirmadas, datas_entrada_confirmadas,
            )
            if doc is None:
                resultado.ignorados.append(f"{nome}: nao e NF-e, NFC-e ou CT-e")
                return
            if doc.chave in vistos:
                resultado.duplicados.append(f"{doc.chave}: {nome}")
                if vistos[doc.chave] != conteudo:
                    resultado.pendencias.append(f"{doc.chave}: XMLs diferentes com a mesma chave; revisar")
                return
            vistos[doc.chave] = conteudo
            resultado.documentos.append(doc)
            if doc.situacao.startswith("REVISAR"):
                resultado.pendencias.append(f"{doc.chave}: {doc.situacao}")
        except (ValueError, ET.ParseError) as exc:
            resultado.pendencias.append(f"{nome}: {exc}")

    for origem in caminhos:
        caminho = Path(origem)
        if not caminho.exists():
            resultado.pendencias.append(f"Caminho nao encontrado: {caminho}")
            continue
        arquivos = sorted(caminho.rglob("*")) if caminho.is_dir() else [caminho]
        for arquivo in arquivos:
            if not arquivo.is_file():
                continue
            if arquivo.suffix.lower() == ".xml":
                try:
                    consumir(str(arquivo), arquivo.read_bytes())
                except OSError as exc:
                    resultado.pendencias.append(f"{arquivo}: {exc}")
            elif arquivo.suffix.lower() == ".zip":
                try:
                    with ZipFile(arquivo) as pacote:
                        for item in pacote.infolist():
                            if item.is_dir() or not item.filename.lower().endswith(".xml"):
                                continue
                            # Limite conservador contra ZIP bomb.
                            if item.file_size > 20_000_000:
                                resultado.pendencias.append(f"{arquivo}!{item.filename}: XML excede 20 MB")
                                continue
                            consumir(f"{arquivo}!{item.filename}", pacote.read(item))
                except (BadZipFile, OSError, RuntimeError, ValueError) as exc:
                    resultado.pendencias.append(f"{arquivo}: nao foi possivel ler ZIP: {exc}")
    por_chave = {doc.chave: doc for doc in resultado.documentos}
    for chave, evento in sorted(cancelamentos.items()):
        if chave in cancelamentos_conflitantes:
            continue
        doc = por_chave.get(chave)
        if doc is None:
            resultado.pendencias.append(
                f"{chave}: evento de cancelamento SEFAZ sem XML original da NF-e no lote"
            )
            continue
        # Emissao propria pode ser uma NF-e de ENTRADA (tpNF 0),
        # como a NF-e 420/1949 de 12/2026, ou uma SAIDA (tpNF 1).
        # A chave, CNPJ, protocolo 135 e situacao original continuam
        # obrigatorios; nao cancelar documentos de terceiros.
        operacao_propria = (
            (doc.direcao == "ENTRADA" and doc.tipo_nf == "0")
            or (doc.direcao == "SAIDA" and doc.tipo_nf == "1")
        )
        if not (
            doc.modelo == "55" and operacao_propria
            and doc.emitente == cnpj and doc.situacao == "AUTORIZADA"
        ):
            resultado.pendencias.append(
                f"{chave}: cancelamento requer NF-e de emissao propria "
                "regular da filial (entrada ou saida); "
                "nao aplicar a documento de terceiros ou pendente"
            )
            continue
        doc.situacao = "CANCELADA_SEFAZ"
        doc.evento_cancelamento = dict(evento)
        resultado.eventos_cancelamento.append(dict(evento))
    resultado.documentos.sort(key=lambda d: (d.emissao, d.modelo, d.chave))
    resultado.pendencias.append(
        "EFD nao pode ser gerada apenas com XMLs: revisar cadastros, escrituracao, "
        "creditos, ajustes, saldos anteriores, inventario e registros aplicaveis."
    )
    return resultado
