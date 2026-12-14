"""Memoria de pre-apuracao ICMS proprio para o E110 a partir de XMLs.

Nao preenche VL_TOT_DEBITOS nem VL_TOT_CREDITOS do E110 automaticamente:
os XMLs do lote nao garantem completude dos registros, ajustes, estornos,
debitos especiais, DIFAL/FCP, saldos ou comprovacao dos creditos de CT-e.

Os valores aqui sao evidencia documental para conferencia, NAO imposto a pagar.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass, field
from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING
import re

from src.sped.gerador_xml_apuracao import CAMPOS_E110

if TYPE_CHECKING:
    from src.sped.gerador_xml_previa import PreviaSpedXML

CENTAVO = Decimal("0.01")


def _valor_documental(texto: object, campo: str) -> Decimal:
    if texto is None or isinstance(texto, bool):
        raise ValueError(f"{campo} ausente ou invalido")
    try:
        valor = Decimal(str(texto))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"{campo} nao numerico") from exc
    if not valor.is_finite() or valor < 0 or valor.quantize(CENTAVO) != valor:
        raise ValueError(f"{campo} invalido ou com mais de duas casas decimais")
    return valor


def _moeda(valor: Decimal) -> str:
    return f"{valor.quantize(CENTAVO):.2f}"


@dataclass(frozen=True)
class PreApuracaoE110XML:
    cnpj: str
    competencia: str
    status: str
    quantidade_nfes_saida_conferidas: int
    quantidade_nfes_saida_encontradas: int
    total_icms_c190_saidas_xml: str
    total_icms_c100_saidas_xml: str
    # Candidato calculado do lote de NF-e, NUNCA debito homologado do E110.
    icms_proprio_debito_candidato_lote: str | None
    conciliacao_c100_c190_sem_divergencias: bool
    icms_c190_por_cfop: dict[str, dict[str, object]]
    documentos_fonte: list[dict[str, object]]
    saldo_credor_anterior_declarado: str | None
    creditos_transferencia_declarados_por_chave: dict[str, str]
    credito_potencial_cte_condicionado: str
    credito_cte_apropriado: None
    sugestao_e110_vl_tot_debitos: None
    sugestao_e110_vl_tot_creditos: None
    campos_e110_nao_conferidos: list[str] = field(default_factory=list)
    pendencias: list[str] = field(default_factory=list)
    icms_a_recolher: None = None
    apto_para_txt: bool = False

    def como_dict(self) -> dict[str, object]:
        return asdict(self)


def montar_pre_apuracao_e110(preview: "PreviaSpedXML") -> PreApuracaoE110XML:
    """Concilia C100/C190 de saidas em memoria, sem presumir E110 completo."""
    c190_cfops: dict[str, dict[str, object]] = defaultdict(
        lambda: {"vl_icms": Decimal("0"), "vl_operacao": Decimal("0"), "registros_c190": 0}
    )
    pendencias: list[str] = []
    documentos: list[dict[str, object]] = []
    total_c190 = Decimal("0")
    total_c100 = Decimal("0")
    total_saida = 0
    conciliadas = 0
    chaves: set[str] = set()
    for doc in preview.documentos:
        c100 = doc.c100
        if c100.get("IND_OPER") != "1":
            continue
        if c100.get("COD_SIT") == "02":
            continue
        total_saida += 1
        chave = doc.chave
        if chave in chaves:
            pendencias.append(f"NF-e duplicada na previa: {chave}")
            continue
        chaves.add(chave)
        if c100.get("COD_MOD") not in {"55", "65"} or c100.get("COD_SIT") != "00":
            pendencias.append(
                f"NF-e {chave} sem situacao regular compativel com esta triagem: "
                f"COD_SIT={c100.get('COD_SIT')}"
            )
            continue
        if not doc.c190:
            pendencias.append(f"NF-e {chave} sem registros C190 candidatos")
            continue
        grupos: list[tuple[str, Decimal, Decimal]] = []
        try:
            icms_doc = _valor_documental(c100.get("VL_ICMS"), "C100.VL_ICMS")
            for grupo in doc.c190:
                if grupo.get("REG") != "C190":
                    raise ValueError("Registro de analise C190 invalido")
                cfop = str(grupo.get("CFOP", "")).strip()
                if not re.fullmatch(r"\d{4}", cfop):
                    raise ValueError("C190 com CFOP invalido")
                vl_icms = _valor_documental(grupo.get("VL_ICMS"), "C190.VL_ICMS")
                vl_opr = _valor_documental(grupo.get("VL_OPR"), "C190.VL_OPR")
                grupos.append((cfop, vl_icms, vl_opr))
        except ValueError as exc:
            pendencias.append(f"NF-e {chave}: {exc}")
            continue
        soma_doc = sum((g[1] for g in grupos), Decimal("0"))
        if soma_doc != icms_doc:
            pendencias.append(
                f"NF-e {chave}: total ICMS C100 ({_moeda(icms_doc)}) "
                f"difere de C190 ({_moeda(soma_doc)})"
            )
        conciliadas += 1
        total_c190 += soma_doc
        total_c100 += icms_doc
        documentos.append({
            "chave": chave,
            "numero": str(c100.get("NUM_DOC", "")),
            "icms_c100_xml": _moeda(icms_doc),
            "icms_c190_xml": _moeda(soma_doc),
            "conciliado_c100_c190": soma_doc == icms_doc,
            "cfops": sorted({g[0] for g in grupos}),
        })
        for cfop, icms, operacao in grupos:
            grupo = c190_cfops[cfop]
            grupo["vl_icms"] += icms
            grupo["vl_operacao"] += operacao
            grupo["registros_c190"] += 1

    total_declarado = preview.resumo.get("icms_destacado_saidas_xml")
    if total_declarado is not None:
        try:
            if _valor_documental(total_declarado, "resumo.ICMS") != total_c190:
                pendencias.append("Somatorio de C190 diverge do ICMS total do resumo XML.")
        except ValueError as exc:
            pendencias.append(f"Resumo de saidas invalido: {exc}")
    if conciliadas != total_saida:
        pendencias.append(
            f"{total_saida - conciliadas} NF-e de saida nao reconciliada(s) em C100/C190."
        )
    # A conciliacao C100/C190 e independente do saldo anterior e dos
    # ajustes. A falta do saldo bloqueia o E110 final, MAS NAO impede
    # calcular o total DOCUMENTAL de ICMS das NF-e ja conciliadas.
    nfes_conciliadas = bool(total_saida and conciliadas == total_saida and not pendencias)
    # A ausencia de CFOPs ou documentos fora do lote exige revisao,
    # nao permite completar os campos do E110 automaticamente.
    if not preview.documentos:
        pendencias.append("Nenhuma NF-e encontrada na previa.")
    saldo: str | None = None
    transferencias: dict[str, str] = {}
    confirm = preview.confirmacoes_apuracao
    if confirm:
        raw = confirm.get("saldo_credor_anterior_informado")
        if raw is not None:
            try:
                saldo = _moeda(_valor_documental(raw, "Saldo credor anterior"))
            except ValueError as exc:
                pendencias.append(str(exc))
        creditos = confirm.get("creditos_transferencia_por_chave") or {}
        if not isinstance(creditos, dict):
            pendencias.append("Creditos da transferencia nao sao dicionario por chave.")
        else:
            for chave, valor in creditos.items():
                if not re.fullmatch(r"\d{44}", str(chave)):
                    pendencias.append("Chave de credito de transferencia invalida.")
                    continue
                try:
                    transferencias[chave] = _moeda(
                        _valor_documental(valor, "Credito transferencia")
                    )
                except ValueError as exc:
                    pendencias.append(f"NF-e {chave}: {exc}")
    if saldo is None:
        pendencias.append("Saldo credor anterior ainda sem confirmacao.")
    if preview.resumo_creditos_cte.get("credito_apropriado") is not None:
        pendencias.append("Credito de CT-e informado sem trilha de homologacao E110; revisar.")
    potencia_raw = preview.resumo_creditos_cte.get("credito_potencial_condicionado", "0.00")
    try:
        potencial = _moeda(_valor_documental(potencia_raw, "Potencial CT-e"))
    except ValueError as exc:
        pendencias.append(str(exc))
        potencial = "0.00"
    # Proposta de debito ICMS PROPRIO restrita ao lote XML conferido.
    # Nao inclui DIFAL, FCP, beneficios, ajustes ou apuracao externa; nao
    # confirma que todas as vendas Full da competencia estao neste lote.
    lote_sem_divergencia = nfes_conciliadas
    debito_candidato_lote = _moeda(total_c190) if lote_sem_divergencia else None
    pendencias.extend([
        "Conferir completude das NF-e/CT-e, documentos referenciados e eventuais devolucoes.",
        "Conferir DIFAL/FCP, ICMS-ST, ajustes, beneficios, estornos e outros debitos/creditos.",
        "Conferir creditos de frete com contrato, CT-e, extrato de repasse e direito a credito.",
        "Conferir cada campo E110 com registros C/D, E111/E116, registros aplicaveis e PVA.",
        "Totais das NF-e nao representam, isoladamente, VL_TOT_DEBITOS ou ICMS a recolher.",
    ])
    resumo_cfops = {
        cfop: {
            "vl_icms": _moeda(grupo["vl_icms"]),
            "vl_operacao": _moeda(grupo["vl_operacao"]),
            "registros_c190": grupo["registros_c190"],
        }
        for cfop, grupo in sorted(c190_cfops.items())
    }
    return PreApuracaoE110XML(
        cnpj=preview.cnpj,
        competencia=preview.competencia,
        status="MEMORIA_DOCUMENTAL_INCOMPLETA",
        quantidade_nfes_saida_conferidas=conciliadas,
        quantidade_nfes_saida_encontradas=total_saida,
        total_icms_c190_saidas_xml=_moeda(total_c190),
        total_icms_c100_saidas_xml=_moeda(total_c100),
        icms_proprio_debito_candidato_lote=debito_candidato_lote,
        conciliacao_c100_c190_sem_divergencias=lote_sem_divergencia,
        icms_c190_por_cfop=resumo_cfops,
        documentos_fonte=documentos,
        saldo_credor_anterior_declarado=saldo,
        creditos_transferencia_declarados_por_chave=transferencias,
        credito_potencial_cte_condicionado=potencial,
        credito_cte_apropriado=None,
        sugestao_e110_vl_tot_debitos=None,
        sugestao_e110_vl_tot_creditos=None,
        campos_e110_nao_conferidos=list(CAMPOS_E110),
        pendencias=pendencias,
    )
