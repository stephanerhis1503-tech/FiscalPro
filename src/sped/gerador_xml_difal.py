"""Conferencia documental DIFAL/FCP da EC 87/2015 na EFD ICMS/IPI.

A leitura registra evidencias para os candidatos C101 e E300/E310.
NAO constitui apuracao, nao confirma direito ou valor a recolher e nao
altera E110, D100/D190 ou o TXT experimental. Leiaute: Guia EFD 3.2.4.
"""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal, InvalidOperation
from typing import Iterable, Mapping
import re

_CENTAVO = Decimal("0.01")
_CAMPOS_XML = ("vFCPUFDest", "vICMSUFDest", "vICMSUFRemet")
_CAMPOS_C101 = {
    "vFCPUFDest": "VL_FCP_UF_DEST",
    "vICMSUFDest": "VL_ICMS_UF_DEST",
    "vICMSUFRemet": "VL_ICMS_UF_REM",
}


def _moeda_documental(texto: object, *, campo: str) -> str | None:
    """Ausencia e distinta de zero expresso no XML."""
    if texto is None or texto == "":
        return None
    valor_texto = str(texto).strip()
    if not re.fullmatch(r"\d+(?:\.\d{1,2})?", valor_texto):
        raise ValueError(f"{campo}: valor XML invalido ou com casas decimais indevidas")
    try:
        valor = Decimal(valor_texto)
    except InvalidOperation as exc:
        raise ValueError(f"{campo}: numero invalido") from exc
    if not valor.is_finite():
        raise ValueError(f"{campo}: numero nao finito")
    return str(valor.quantize(_CENTAVO))


def triar_difal_nfe(
    *,
    chave: str,
    numero: str,
    direcao: str,
    uf_emitente: str,
    uf_destino: str,
    ind_final: str,
    ind_ie_dest: str,
    id_dest: str,
    valores_total_xml: Mapping[str, object],
    valores_itens_xml: Iterable[Mapping[str, object]] = (),
) -> dict[str, object] | None:
    """Faz triagem sem aplicar aliquota, inferir zero nem gerar C101.

    Analisa apenas saidas interestaduais com UF de destino conhecida.
    Mesmo com valores preenchidos, o C101 fica CANDIDATO e E300/E310
    dependem de guias, ajustes e situacao perante a UF de destino.
    """
    if direcao != "SAIDA" or not uf_destino or uf_destino == uf_emitente:
        return None
    if not re.fullmatch(r"[A-Z]{2}", uf_destino):
        raise ValueError("UF de destino invalida na triagem DIFAL")
    total = {
        campo: _moeda_documental(valores_total_xml.get(campo), campo=campo)
        for campo in _CAMPOS_XML
    }
    itens = list(valores_itens_xml)
    itens_com_difal = 0
    totais_itens: dict[str, Decimal] = {campo: Decimal("0") for campo in _CAMPOS_XML}
    itens_incompletos = 0
    for item in itens:
        valores = {
            campo: _moeda_documental(item.get(campo), campo=campo)
            for campo in _CAMPOS_XML
        }
        if any(v is not None for v in valores.values()):
            itens_com_difal += 1
            if any(v is None for v in valores.values()):
                itens_incompletos += 1
            for campo, v in valores.items():
                if v is not None:
                    totais_itens[campo] += Decimal(v)

    alertas: list[str] = []
    qualifica = (
        id_dest == "2" and ind_final == "1" and ind_ie_dest == "9"
    )
    if ind_final not in {"0", "1"} or ind_ie_dest not in {"1", "2", "9"} or id_dest not in {"1", "2", "3"}:
        status = "REVISAR_INDICADORES_DESTINATARIO"
        alertas.append("Confirmar idDest=2, indFinal=1 e indIEDest=9 no XML.")
    elif not qualifica:
        status = "FORA_HIPOTESE_C101_NAO_CONTRIBUINTE"
        if any(v is not None and Decimal(v) > 0 for v in total.values()):
            alertas.append("XML possui valores DIFAL/FCP mas indicadores nao enquadram o destino como consumidor final nao contribuinte; revisar.")
    elif any(v is None for v in total.values()):
        status = "REVISAR_TOTAL_XML_INCOMPLETO"
        ausentes = [campo for campo, v in total.items() if v is None]
        alertas.append(
            "ICMSTot sem campo(s) " + ", ".join(ausentes)
            + "; vazio NAO deve ser convertido automaticamente em zero."
        )
    else:
        status = "C101_CANDIDATO_NAO_HOMOLOGADO"

    if itens_com_difal and itens_incompletos:
        alertas.append("Alguns itens possuem grupo ICMSUFDest incompleto: conferir.")
    if itens_com_difal and all(v is not None for v in total.values()):
        for campo, v in total.items():
            # So comparar somatorio quando todos os itens contem dado para o campo.
            if itens_com_difal == len(itens) and not itens_incompletos and Decimal(v) != totais_itens[campo]:
                alertas.append(f"{campo}: valor de ICMSTot difere do somatorio dos itens.")
    c101 = (
        {_CAMPOS_C101[campo]: v for campo, v in total.items()}
        if status == "C101_CANDIDATO_NAO_HOMOLOGADO"
        else None
    )
    return {
        "chave": chave,
        "numero": numero,
        "uf_destino": uf_destino,
        "id_dest": id_dest,
        "ind_final": ind_final,
        "ind_ie_dest": ind_ie_dest,
        "status": status,
        "valores_xml": total,
        "valores_itens_informados": {
            "quantidade_itens_com_grupo": itens_com_difal,
            "quantidade_itens_incompletos": itens_incompletos,
            "somas_parciais": {
                campo: str(valor.quantize(_CENTAVO))
                for campo, valor in totais_itens.items()
            } if itens_com_difal else {},
        },
        "c101_candidato": c101,
        "alertas": alertas,
    }


def resumir_difal_nfe(triagens: Iterable[Mapping[str, object]]) -> dict[str, object]:
    """Totais documentais separados de valores efetivamente recolhidos."""
    itens = list(triagens)
    por_uf: dict[str, dict[str, object]] = defaultdict(
        lambda: {"quantidade": 0, "c101_candidatos": 0, "pendentes": 0,
                 "fcp_xml_informado": Decimal("0"), "difal_xml_informado": Decimal("0")}
    )
    total_difal = Decimal("0")
    total_fcp = Decimal("0")
    completos = 0
    for t in itens:
        uf = str(t["uf_destino"])
        dados = por_uf[uf]
        dados["quantidade"] += 1
        if t["status"] == "C101_CANDIDATO_NAO_HOMOLOGADO":
            dados["c101_candidatos"] += 1
            completos += 1
        else:
            dados["pendentes"] += 1
        valores = t["valores_xml"]
        difal = valores.get("vICMSUFDest")
        fcp = valores.get("vFCPUFDest")
        if difal is not None:
            total_difal += Decimal(difal)
            dados["difal_xml_informado"] += Decimal(difal)
        if fcp is not None:
            total_fcp += Decimal(fcp)
            dados["fcp_xml_informado"] += Decimal(fcp)
    return {
        "quantidade_nfes_interuf": len(itens),
        "quantidade_c101_candidatos": completos,
        "quantidade_para_revisar": len(itens) - completos,
        "difal_uf_destino_documentado": str(total_difal.quantize(_CENTAVO)),
        "fcp_uf_destino_documentado": str(total_fcp.quantize(_CENTAVO)),
        "por_uf": {
            uf: {
                "quantidade": d["quantidade"],
                "c101_candidatos": d["c101_candidatos"],
                "pendentes": d["pendentes"],
                "difal_xml_informado": str(d["difal_xml_informado"].quantize(_CENTAVO)),
                "fcp_xml_informado": str(d["fcp_xml_informado"].quantize(_CENTAVO)),
            }
            for uf, d in sorted(por_uf.items())
        },
        "apuracao_e300_e310_concluida": False,
        "difal_recolher": None,
        "fcp_recolher": None,
        "observacao": (
            "Totais de valores EXPRESSOS nas NF-e, nao apuracao tributaria; "
            "dados ausentes nao foram tratados como zero. "
            "Nao somar automaticamente DIFAL/FCP ao E110 de ICMS proprio."
        ),
    }


def formatar_painel_difal_nfe(
    triagens: Iterable[Mapping[str, object]],
    resumo: Mapping[str, object],
    *,
    cnpj: str,
    competencia: str,
) -> str:
    """Texto legivel de conferencia, preservado na previa JSON."""
    itens = sorted(list(triagens), key=lambda x: (str(x["uf_destino"]), str(x["numero"]), str(x["chave"])))
    linhas = [
        "CONFERENCIA DIFAL E FCP - DOCUMENTAL / NAO TRANSMITIR",
        f"CNPJ: {cnpj} | Competencia: {competencia}",
        f"NF-e interestaduais na triagem: {resumo['quantidade_nfes_interuf']}",
        f"C101 candidatos: {resumo['quantidade_c101_candidatos']} | Para revisar: {resumo['quantidade_para_revisar']}",
        f"DIFAL destino informado nos XMLs: R$ {str(resumo['difal_uf_destino_documentado']).replace('.', ',')}",
        f"FCP destino informado nos XMLs: R$ {str(resumo['fcp_uf_destino_documentado']).replace('.', ',')}",
        "VALORES PARCIAIS: campos XML ausentes nao foram estimados nem zerados.",
        "E300/E310/E316 NAO GERADOS. Recolhimentos e ajustes por UF pendentes.",
        "",
        "POR UF DESTINO:",
    ]
    for uf, d in resumo["por_uf"].items():
        linhas.append(
            f"{uf}: {d['quantidade']} nota(s) | "
            f"DIFAL XML R$ {str(d['difal_xml_informado']).replace('.', ',')} | "
            f"FCP XML R$ {str(d['fcp_xml_informado']).replace('.', ',')} | "
            f"C101 candidatos {d['c101_candidatos']}"
        )
    if not itens:
        linhas.append("Nenhuma NF-e de saida interestadual nesta previa.")
    for idx, item in enumerate(itens, 1):
        valores = item["valores_xml"]
        linhas += [
            "",
            "=" * 68,
            f"{idx}. NF-e {item['numero']} | {item['uf_destino']} | CHAVE: {item['chave']}",
            f"Situacao: {item['status']}",
            f"Indicadores XML: idDest={item['id_dest'] or 'AUSENTE'}, "
            f"indFinal={item['ind_final'] or 'AUSENTE'}, "
            f"indIEDest={item['ind_ie_dest'] or 'AUSENTE'}",
            "DIFAL destino (ICMSTot): " + (valores["vICMSUFDest"] if valores["vICMSUFDest"] is not None else "AUSENTE"),
            "FCP destino (ICMSTot): " + (valores["vFCPUFDest"] if valores["vFCPUFDest"] is not None else "AUSENTE"),
            "ICMS UF remetente (ICMSTot): " + (valores["vICMSUFRemet"] if valores["vICMSUFRemet"] is not None else "AUSENTE"),
            "C101: " + ("CANDIDATO - CONFERIR" if item["c101_candidato"] else "NAO GERADO"),
        ]
        linhas.extend("  - " + str(alerta) for alerta in item["alertas"])
    linhas += [
        "",
        "C101 e E300/E310 serao elaborados somente apos conciliacao e conferencia fiscal.",
        "ICMS proprio do C190/E110 nao inclui automaticamente os valores de DIFAL/FCP.",
        "Arquivo TXT definitivo permanece bloqueado para PVA/transmissao.",
    ]
    return "\n".join(linhas)
