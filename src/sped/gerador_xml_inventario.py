"""Inventario documental para a futura geracao assistida da EFD ICMS/IPI.

Etapa 1: leitura/triagem. Nao produz arquivo SPED nem presume creditos fiscais.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterable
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


@dataclass
class InventarioXML:
    cnpj_empresa: str
    competencia: str
    documentos: list[DocumentoXML] = field(default_factory=list)
    pendencias: list[str] = field(default_factory=list)
    duplicados: list[str] = field(default_factory=list)
    ignorados: list[str] = field(default_factory=list)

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
                    "documentos": [asdict(d) for d in self.documentos],
                    "pendencias": self.pendencias,
                    "duplicados": self.duplicados,
                    "ignorados": self.ignorados,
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


def _parse_documento(dados: bytes, origem: str, cnpj: str, competencia: str) -> DocumentoXML | None:
    raiz = _sem_namespace(ET.fromstring(dados))
    inf = raiz.find(".//infNFe")
    transporte = False
    if inf is None:
        inf = raiz.find(".//infCte")
        transporte = True
    if inf is None:
        return None

    ide = _filho(inf, "ide")
    emit = _filho(inf, "emit")
    dest = _filho(inf, "dest") or _filho(inf, "destinatario")
    emitente = _campo(emit, "CNPJ") or _campo(emit, "CPF")
    destinatario = _campo(dest, "CNPJ") or _campo(dest, "CPF")
    emissao = _campo(ide, "dhEmi") or _campo(ide, "dEmi")
    numero = _campo(ide, "nNF") or _campo(ide, "nCT")
    modelo = _campo(ide, "mod")
    serie = _campo(ide, "serie")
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
    if emitente == cnpj:
        direcao = "SAIDA"
    elif destinatario == cnpj:
        direcao = "ENTRADA"
    else:
        raise ValueError("CNPJ da empresa nao consta como emitente nem destinatario")

    # Na entrada, a data de escrituracao pode ser posterior a emissao.
    # Nao aceitar automaticamente em novembro uma nota de outubro: exigir
    # confirmacao manual da data efetiva de entrada (DT_E_S do C100).
    inicio_mes = datetime.strptime("01/" + competencia, "%d/%m/%Y")
    pendencia_data_entrada = direcao == "ENTRADA" and data < inicio_mes
    if data.strftime("%m/%Y") != competencia and not pendencia_data_entrada:
        raise ValueError(f"Documento de outra competencia ({data:%m/%Y})")

    prot = raiz.find(".//protCTe/infProt") if transporte else raiz.find(".//protNFe/infProt")
    status = _campo(prot, "cStat")
    if status and status not in {"100", "150"}:
        situacao = f"REVISAR_STATUS_{status}"
    elif not status:
        situacao = "REVISAR_SEM_PROTOCOLO"
    else:
        situacao = "AUTORIZADA"
    if pendencia_data_entrada:
        # Documento candidato, nao lancamento confirmado no periodo.
        situacao = "REVISAR_DATA_ENTRADA" if situacao == "AUTORIZADA" else situacao + "_DATA_ENTRADA"
    if not transporte and _campo(ide, "finNFe") == "4":
        situacao += "_DEVOLUCAO"

    total = _campo(inf, "vPrest/vTPrest") if transporte else _campo(inf, "total/ICMSTot/vNF")
    return DocumentoXML(
        chave=chave, modelo=modelo, numero=numero, serie=serie,
        emissao=emissao, emitente=emitente, destinatario=destinatario,
        valor=total, direcao=direcao, situacao=situacao,
        origem=origem, itens=len(inf.findall("det")),
    )


def inventariar_xmls(caminhos: Iterable[str | Path], cnpj_empresa: str, competencia: str) -> InventarioXML:
    """Processa XMLs, diretorios recursivos e ZIPs sem descompactar em disco.

    O controle por chave impede dupla escrituracao; conflito entre conteudos
    da mesma chave exige revisao. A saida e somente um inventario de triagem.
    """
    cnpj = re.sub(r"\D", "", cnpj_empresa)
    if len(cnpj) != 14:
        raise ValueError("Informe o CNPJ da empresa com 14 digitos")
    if not re.fullmatch(r"(0[1-9]|1[0-2])/\d{4}", competencia):
        raise ValueError("Competencia deve estar no formato MM/AAAA")
    resultado = InventarioXML(cnpj, competencia)
    vistos: dict[str, bytes] = {}

    def consumir(nome: str, conteudo: bytes) -> None:
        try:
            doc = _parse_documento(conteudo, nome, cnpj, competencia)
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
    resultado.documentos.sort(key=lambda d: (d.emissao, d.modelo, d.chave))
    resultado.pendencias.append(
        "EFD nao pode ser gerada apenas com XMLs: revisar cadastros, escrituracao, "
        "creditos, ajustes, saldos anteriores, inventario e registros aplicaveis."
    )
    return resultado
