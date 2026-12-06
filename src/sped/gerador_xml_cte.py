"""Previa D100/D190 do CT-e modelo 57 na perspectiva do tomador.

Nao calcula credito ICMS nem monta registro SPED TXT. A falta de CT-e
referenciado num lote nao significa, por si, falta de escrituracao.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Iterable
from zipfile import ZipFile
import re
import xml.etree.ElementTree as ET

from src.sped.gerador_xml_inventario import _campo, _sem_namespace, DocumentoXML


@dataclass
class PreviaCTe:
    chave: str
    d100: dict[str, str]
    d190: list[dict[str, str]] = field(default_factory=list)
    nfe_referenciadas: list[str] = field(default_factory=list)
    prestador_0150: dict[str, str] = field(default_factory=dict)
    icms_destacado_xml: str = "0.00"
    tratamento_credito: str = "NAO_CLASSIFICADO"
    ibs_destacado_xml: str = "0.00"
    cbs_destacada_xml: str = "0.00"
    observacoes: list[str] = field(default_factory=list)


def _monetario(valor: str) -> str:
    try:
        numero = Decimal(valor or "0")
        if not numero.is_finite() or numero < 0:
            raise InvalidOperation
        return str(numero.quantize(Decimal("0.01")))
    except InvalidOperation as exc:
        raise ValueError(f"Valor invalido no CT-e: {valor!r}") from exc


def _abrir_xml(origem: str) -> bytes:
    # Origem e definida pelo inventario, nao por entrada arbitraria do usuario.
    if "!" in origem:
        zip_path, interno = origem.split("!", 1)
        if zip_path.lower().endswith(".zip"):
            with ZipFile(zip_path) as pacote:
                return pacote.read(interno)
    return Path(origem).read_bytes()


def _data_emissao(data: str) -> str:
    return datetime.fromisoformat(data[:10]).strftime("%d%m%Y")


TRATAMENTOS_CREDITO_CTE = frozenset({"NAO_CLASSIFICADO", "SEM_CREDITO", "CREDITO_A_CONFERIR"})


def sugerir_ctes_credito_a_conferir(
    documentos: Iterable[DocumentoXML],
    classificacoes_atuais: dict[str, str] | None = None,
) -> dict[str, str]:
    """Seleciona CT-e autorizados e tomados, ainda sem tratamento declarado.

    A mudanca de status nao confirma direito a credito, nao valida custeio e
    nao altera D100/D190/E110 nem autoriza SPED TXT. Preserva as escolhas ja feitas.
    """
    atuais = classificacoes_atuais or {}
    propostas: dict[str, str] = {}
    for doc in documentos:
        if (
            doc.modelo == "57"
            and doc.direcao == "ENTRADA"
            and doc.situacao == "AUTORIZADA"
            and atuais.get(doc.chave, "NAO_CLASSIFICADO") == "NAO_CLASSIFICADO"
        ):
            propostas[doc.chave] = "CREDITO_A_CONFERIR"
    return propostas



def criar_previa_cte(
    documento: DocumentoXML, tratamento_credito: str = "NAO_CLASSIFICADO",
) -> PreviaCTe:
    if tratamento_credito not in TRATAMENTOS_CREDITO_CTE:
        raise ValueError("Classificacao do ICMS do CT-e invalida")
    if documento.modelo != "57":
        raise ValueError("Documento nao e CT-e modelo 57")
    raiz = _sem_namespace(ET.fromstring(_abrir_xml(documento.origem)))
    inf = raiz.find(".//infCte")
    if inf is None:
        raise ValueError("infCte nao encontrada")
    ide = inf.find("ide")
    emit = inf.find("emit")
    ender_emit = emit.find("enderEmit") if emit is not None else None
    prestador_cnpj = _campo(emit, "CNPJ")
    prestador_cpf = _campo(emit, "CPF")
    prestador_0150 = {
        "COD_PART": prestador_cnpj or prestador_cpf,
        "NOME": _campo(emit, "xNome"),
        "COD_PAIS": _campo(ender_emit, "cPais"),
        "CNPJ": prestador_cnpj,
        "CPF": prestador_cpf,
        "IE": _campo(emit, "IE"),
        "COD_MUN": _campo(ender_emit, "cMun"),
        "UF_CONFERENCIA": _campo(ender_emit, "UF"),
        # Endereco fiscal somente quando informado no XML do participante.
        "END": _campo(ender_emit, "xLgr"),
        "NUM": _campo(ender_emit, "nro"),
        "COMPL": _campo(ender_emit, "xCpl"),
        "BAIRRO": _campo(ender_emit, "xBairro"),
    }
    valor_total = _monetario(_campo(inf, "vPrest/vTPrest"))
    inf_imposto = inf.find("imp/ICMS")
    grupo_icms = next(iter(inf_imposto), None) if inf_imposto is not None else None
    # Distinguir campo inexistente de imposto efetivamente zerado no XML.
    base_xml_informada = bool(_campo(grupo_icms, "vBC"))
    icms_xml_informado = bool(_campo(grupo_icms, "vICMS"))
    reducao_xml = _campo(grupo_icms, "vRedBC")
    cst_doc = _campo(grupo_icms, "CST")
    aliquota_doc = _campo(grupo_icms, "pICMS")
    base_doc = _monetario(_campo(grupo_icms, "vBC"))
    imposto_doc = _monetario(_campo(grupo_icms, "vICMS"))
    # No D190 o CST de transporte usa origem 0 (regra estrutural da EFD),
    # mas o enquadramento tributario segue sob o enfoque do declarante.
    # Nunca escrever este candidato no CST_ICMS oficial automaticamente.
    cst_candidato = "0" + cst_doc if re.fullmatch(r"\d{2}", cst_doc) else ""
    conferencia_calculo = "NAO_APLICAVEL"
    if _campo(grupo_icms, "vBC") and _campo(grupo_icms, "vICMS"):
        if aliquota_doc:
            try:
                aliquota_num = Decimal(aliquota_doc)
                if not aliquota_num.is_finite() or aliquota_num < 0:
                    raise InvalidOperation
                esperado = (Decimal(base_doc) * aliquota_num / 100).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP,
                )
                conferencia_calculo = (
                    "CONFERENCIA_MATEMATICA_OK"
                    if abs(esperado - Decimal(imposto_doc)) <= Decimal("0.01")
                    else "DIVERGENCIA_MATEMATICA_XML"
                )
            except InvalidOperation:
                conferencia_calculo = "ALIQUOTA_XML_INVALIDA"
        else:
            conferencia_calculo = "ALIQUOTA_XML_A_CONFERIR"
    ini = documento.uf_inicio_prestacao
    fim = documento.uf_fim_prestacao
    tipo_cte = _campo(ide, "tpCTe")
    if tipo_cte and tipo_cte not in {"0", "1", "2", "3", "4", "5", "6"}:
        raise ValueError("tpCTe invalido no XML")
    municipio_inicio = _campo(ide, "cMunIni")
    municipio_fim = _campo(ide, "cMunFim")
    # Nao deduzir municipio apenas pela UF ou endereco do transportador.
    for campo, valor in (
        ("cMunIni", municipio_inicio), ("cMunFim", municipio_fim)
    ):
        if valor and not re.fullmatch(r"\d{7}", valor):
            raise ValueError(f"{campo} invalido no CT-e")
    # 1353: transporte tomado internamente por comercio;
    # 2353: transporte tomado em prestacao interestadual por comercio.
    # Somente candidato, revisar a atividade do estabelecimento e CFOP.
    cfop_candidato = "1353" if ini and ini == fim else "2353" if ini and fim else "REVISAR"
    chaves_nfe = sorted({
        (e.text or "").strip() for e in inf.findall("infCTeNorm/infDoc/infNFe/chave")
        if re.fullmatch(r"\d{44}", (e.text or "").strip())
    })
    protocolo = _campo(raiz.find(".//protCTe/infProt"), "cStat")
    situacao = "00" if protocolo in {"100", "150"} else "REVISAR"
    # D100.IND_FRT (Guia EFD): 1 = frete por conta do
    # destinatario/remetente. O tomador identificado no CT-e e quem
    # contrata e arca com a prestacao. Para toma4/exped/receb ou
    # divergencias de papel, nao presumir o indicador fiscal.
    indicador_frete = ""
    if (
        documento.direcao == "ENTRADA"
        and documento.tomador_papel in {"rem", "dest"}
        and documento.tomador_cnpj
        and documento.tomador_cnpj == (
            _campo(inf.find(documento.tomador_papel), "CNPJ")
            or _campo(inf.find(documento.tomador_papel), "CPF")
        )
    ):
        indicador_frete = "1"
    d100 = {
        "REG": "D100",
        "IND_OPER": "0" if documento.direcao == "ENTRADA" else "1",
        "IND_EMIT": "1" if documento.direcao == "ENTRADA" else "0",
        "COD_PART": _campo(emit, "CNPJ") or _campo(emit, "CPF"),
        "COD_MOD": "57", "COD_SIT": situacao,
        "SER": documento.serie, "NUM_DOC": documento.numero,
        "CHV_CTE": documento.chave, "DT_DOC": _data_emissao(documento.emissao),
        "TP_CTE": tipo_cte,
        "COD_MUN_ORIG": municipio_inicio,
        "COD_MUN_DEST": municipio_fim,
        "DT_A_P": _data_emissao(documento.data_entrada_efetiva) if documento.data_entrada_efetiva else "",
        "VL_DOC": valor_total,
        "IND_FRT": indicador_frete,
        "VL_BC_ICMS": "REVISAR_CREDITO",
        "VL_ICMS": "REVISAR_CREDITO",
        "VL_SERV": valor_total,
    }
    d190 = [{
        "REG": "D190", "CST_ICMS": "REVISAR_ORIGEM",
        "CFOP": cfop_candidato, "ALIQ_ICMS": aliquota_doc,
        "VL_OPR": valor_total,
        "VL_BC_ICMS": "REVISAR_CREDITO",
        "VL_ICMS": "REVISAR_CREDITO",
        "CST_ORIGINAL_XML": cst_doc,
        "BASE_ICMS_XML": base_doc,
        "ICMS_DESTACADO_XML": imposto_doc,
        "BASE_ICMS_XML_INFORMADA": base_xml_informada,
        "ICMS_XML_INFORMADO": icms_xml_informado,
        "REDUCAO_BC_XML": reducao_xml,
        "CST_EFD_CANDIDATO": cst_candidato,
        "CONFERENCIA_CALCULO_XML": conferencia_calculo,
    }]
    # Para aquisicoes sem direito a credito, os campos de imposto/base e
    # aliquota nao devem ser preenchidos como credito do tomador.
    # Destaque do XML permanece disponivel separadamente para auditoria.
    if tratamento_credito == "SEM_CREDITO":
        d100["VL_BC_ICMS"] = ""
        d100["VL_ICMS"] = ""
        d190[0]["ALIQ_ICMS"] = ""
        d190[0]["VL_BC_ICMS"] = ""
        d190[0]["VL_ICMS"] = ""

    avisos = [
        "Registro D100/D190 apenas candidato: confirmar CFOP de aquisicao conforme atividade.",
        "ICMS destacado no XML nao equivale a credito apropriavel; revisar direito a credito.",
        "CST candidato EFD (0 + CST do CT-e) e apenas referencia tecnica; "
        "confirmar CST conforme enfoque do declarante antes de preencher D190.",
    ]
    if conferencia_calculo == "DIVERGENCIA_MATEMATICA_XML":
        avisos.append("Base, aliquota e ICMS do XML do CT-e divergem matematicamente; revisar.")
    if conferencia_calculo == "ALIQUOTA_XML_INVALIDA":
        avisos.append("Aliquota do CT-e invalida no grupo ICMS: revisar documento.")
    if not d100["DT_A_P"]:
        avisos.append("DT_A_P nao informada: confirmar data da prestacao/aquisicao para EFD.")
    if tratamento_credito == "SEM_CREDITO":
        avisos.append(
            "Tomador informou SEM CREDITO; conferir suporte fiscal antes da EFD/PVA."
        )
    elif tratamento_credito == "CREDITO_A_CONFERIR":
        avisos.append(
            "Possivel credito em analise: nao apropriado nem calculado automaticamente."
        )
    if documento.direcao != "ENTRADA":
        avisos.append("CT-e nao tomado pelo estabelecimento; conferir sentido da operacao.")
    if not ini or not fim:
        avisos.append("UF de inicio ou fim da prestacao ausente.")
    if not municipio_inicio or not municipio_fim:
        avisos.append("Municipios de origem/destino (cMunIni/cMunFim) ausentes no CT-e; D100 pendente.")
    if not tipo_cte:
        avisos.append("Tipo do CT-e (tpCTe) nao informado no XML; D100 pendente.")
    if not chaves_nfe:
        avisos.append("Sem chaves NF-e vinculadas no CT-e.")
    if situacao != "00":
        avisos.append("CT-e sem autorizacao comprovada por protocolo.")
    if not prestador_0150["COD_PART"]:
        avisos.append("Transportadora sem CPF/CNPJ: cadastro 0150 pendente.")
    if not prestador_0150["NOME"] or not prestador_0150["COD_MUN"]:
        avisos.append("Cadastro 0150 da transportadora incompleto; revisar nome e municipio.")
    return PreviaCTe(
        chave=documento.chave, d100=d100, d190=d190,
        nfe_referenciadas=chaves_nfe,
        prestador_0150=prestador_0150,
        icms_destacado_xml=imposto_doc,
        tratamento_credito=tratamento_credito,
        ibs_destacado_xml=_monetario(_campo(inf, "imp/IBSCBS/gIBSCBS/vIBS")),
        cbs_destacada_xml=_monetario(_campo(inf, "imp/IBSCBS/gIBSCBS/gCBS/vCBS")),
        observacoes=avisos,
    )


def conciliar_ctes_nfes(
    documentos: Iterable[DocumentoXML],
    previas_cte: Iterable[PreviaCTe],
) -> dict[str, object]:
    nfe_saidas = {doc.chave for doc in documentos if doc.modelo in {"55", "65"} and doc.direcao == "SAIDA"}
    ctes = list(previas_cte)
    referenciadas = {ch for cte in ctes for ch in cte.nfe_referenciadas}
    sem_cte = sorted(nfe_saidas - referenciadas)
    referenciadas_fora_lote = sorted(referenciadas - nfe_saidas)
    return {
        "qtd_ctes": len(ctes),
        "qtd_nfes_saidas_no_lote": len(nfe_saidas),
        "qtd_nfes_com_cte_no_lote": len(nfe_saidas & referenciadas),
        "nfes_sem_cte_correspondente_no_lote": sem_cte,
        "nfes_referenciadas_no_cte_fora_lote": referenciadas_fora_lote,
        "valor_frete_ctes_xml": str(sum((Decimal(x.d100["VL_DOC"]) for x in ctes), Decimal("0")).quantize(Decimal("0.01"))),
        "icms_destacado_ctes_xml": str(sum((Decimal(x.icms_destacado_xml) for x in ctes), Decimal("0")).quantize(Decimal("0.01"))),
        "ibs_destacado_ctes_xml": str(sum((Decimal(x.ibs_destacado_xml) for x in ctes), Decimal("0")).quantize(Decimal("0.01"))),
        "cbs_destacada_ctes_xml": str(sum((Decimal(x.cbs_destacada_xml) for x in ctes), Decimal("0")).quantize(Decimal("0.01"))),
        "credito_icms_ctes": None,
        "sem_cte_nao_prova_irregularidade": True,
    }
