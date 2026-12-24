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
    uf_origem: str = "A CONFERIR",
    situacao_e300: Mapping[str, object] | None = None,
) -> str:
    """Triagem XML com estado opcional da apuracao E300/E310/E316.

    Sem situacao_e300, preserva o checklist documental antigo; quando
    recebido, o painel nao pode dizer 'NAO GERADOS' se ha candidatos.
    """
    itens = sorted(list(triagens), key=lambda x: (str(x["uf_destino"]), str(x["numero"]), str(x["chave"])))
    linhas = [
        "CONFERENCIA DIFAL E FCP - DOCUMENTAL / NAO TRANSMITIR",
        f"CNPJ: {cnpj} | Competencia: {competencia}",
        f"NF-e interestaduais na triagem: {resumo['quantidade_nfes_interuf']}",
        f"C101 candidatos: {resumo['quantidade_c101_candidatos']} | Para revisar: {resumo['quantidade_para_revisar']}",
        f"DIFAL destino informado nos XMLs: R$ {str(resumo['difal_uf_destino_documentado']).replace('.', ',')}",
        f"FCP destino informado nos XMLs: R$ {str(resumo['fcp_uf_destino_documentado']).replace('.', ',')}",
        "VALORES PARCIAIS: campos XML ausentes nao foram estimados nem zerados.",
        (
            "E300/E310/E316: registros ainda pendentes de revisao na sessao."
            if situacao_e300 is not None and not situacao_e300.get("candidatos_por_uf")
            else (
                f"E300/E310/E316: {len(situacao_e300['candidatos_por_uf'])} "
                f"UF(s) com registros candidatos; "
                f"{situacao_e300['total_pendencias']} pendencia(s) na conferencia."
                if situacao_e300 is not None
                else "E300/E310/E316 NAO GERADOS. Recolhimentos e ajustes por UF pendentes."
            )
        ),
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
    linhas.append("")
    if situacao_e300 is None:
        # A leitura documental standalone permanece igual a versao anterior.
        linhas += [
            "C101 e E300/E310 serao elaborados somente apos conciliacao e conferencia fiscal.",
            "ICMS proprio do C190/E110 nao inclui automaticamente os valores de DIFAL/FCP.",
            "Arquivo TXT definitivo permanece bloqueado para PVA/transmissao.",
            "",
            formatar_checklist_e300_e310(
                preparar_memoria_e300_e310_por_uf(itens, uf_origem=uf_origem),
            ),
        ]
    else:
        linhas += [
            "C101: candidatos da triagem XML; conferir tratamento fiscal no TXT.",
            "E300/E310/E316: memoria por UF informada pelo usuario; "
            "o resultado atualizado esta no quadro de apuracao acima.",
            "A conciliacao de totais NAO certifica pagamentos, creditos nem "
            "a validacao do novo TXT no PVA.",
            "ICMS proprio do C190/E110 nao inclui automaticamente DIFAL/FCP.",
            "Arquivo TXT definitivo permanece bloqueado; NAO TRANSMITIR.",
        ]
    return "\n".join(linhas)


def preparar_memoria_e300_e310_por_uf(
    triagens: Iterable[Mapping[str, object]], *, uf_origem: str,
) -> dict[str, object]:
    """Checklist para futura apuracao do DIFAL/FCP, sem registros SPED.

    O C101 candidato nao comprova, por si, exigibilidade, pagamento ou
    saldo a recolher. Preserva as pendencias para cada UF e o remetente.
    Nao insere automaticamente valores em E300, E310, E316 ou E110.
    """
    itens = list(triagens)
    resumo = resumir_difal_nfe(itens)
    estados: dict[str, dict[str, object]] = {}
    for uf, valores in resumo["por_uf"].items():
        pendentes = [
            str(item["chave"])
            for item in itens
            if item["uf_destino"] == uf
            and item["status"] != "C101_CANDIDATO_NAO_HOMOLOGADO"
        ]
        estados[uf] = {
            "uf_destino": uf,
            "qtd_nfe": valores["quantidade"],
            "qtd_c101_candidatos": valores["c101_candidatos"],
            "chaves_para_revisar": sorted(pendentes),
            "difal_documental": valores["difal_xml_informado"],
            "fcp_documental": valores["fcp_xml_informado"],
            "c101_homologados": False,
            "saldo_credor_anterior": None,
            "ajustes_e_devolucoes_conferidos": False,
            "recolhimentos_comprovados": None,
            "inscricao_uf_destino_e_0015_conferidos": False,
            "vl_recol_difal": None,
            "vl_recol_fcp": None,
            "e300_e310_prontos": False,
            "e316_pronto": False,
            "acao": (
                "Conferir documentos e devolucoes, regime de recolhimento na UF, "
                "cadastro 0015 se aplicavel, pagamentos GNRE/DARE e ajustes; "
                "apurar E300/E310 e obrigacoes E316 sem presumir saldo."
            ),
        }
    return {
        "uf_origem": uf_origem,
        "uf_origem_e300_conferida": False,
        "ufs_destino": estados,
        "qtd_ufs_destino": len(estados),
        "total_difal_documental": resumo["difal_uf_destino_documentado"],
        "total_fcp_documental": resumo["fcp_uf_destino_documentado"],
        "total_recolher": None,
        "e300_e310_prontos": False,
        "e316_pronto": False,
        "alerta": (
            "Memoria somente de conferencia; obrigatoriedade e forma "
            "de apuracao das UF origem/destino precisam de validacao. "
            "Nenhum registro do bloco E foi criado."
        ),
    }


def formatar_checklist_e300_e310(memoria: Mapping[str, object]) -> str:
    """Checklist humano por UF; nao representa lancamento SPED."""
    linhas = [
        "PRE-APURACAO DIFAL/FCP POR UF - SEM LANCAMENTO NO BLOCO E",
        f"UF de origem: {memoria['uf_origem']} - apuracao de origem NAO CONFERIDA",
        "DIFAL documental do lote: R$ " + str(memoria["total_difal_documental"]).replace(".", ","),
        "FCP documental do lote: R$ " + str(memoria["total_fcp_documental"]).replace(".", ","),
        "TOTAL A RECOLHER: INDEFINIDO. Pagamentos, saldos e ajustes nao conferidos.",
        "",
    ]
    for uf, info in memoria["ufs_destino"].items():
        linhas.extend([
            f"{uf}: {info['qtd_nfe']} NF-e | {info['qtd_c101_candidatos']} C101 candidato(s)",
            f"  DIFAL XML: R$ {str(info['difal_documental']).replace('.', ',')} "
            f"| FCP XML: R$ {str(info['fcp_documental']).replace('.', ',')}",
            "  C101 homologado: NAO | E300/E310/E316: PENDENTES",
            "  Conferir: extrato de recolhimento, GNRE/DARE, inscricao e regime por UF,",
            "  devolucoes, ajustes e demais operacoes antes da apuracao.",
        ])
        if info["chaves_para_revisar"]:
            linhas.append("  Chaves pendentes: " + ", ".join(info["chaves_para_revisar"]))
    linhas.extend([
        "",
        "E300/E310 DA UF DE ORIGEM: aplicabilidade e apuracao ainda a conferir.",
        "NAO contabilizar DIFAL de destino como debito de ICMS proprio do E110.",
        "NAO TRANSMITIR. Sem total de imposto devido ou comprovante de pagamento.",
    ])
    return "\n".join(linhas)
