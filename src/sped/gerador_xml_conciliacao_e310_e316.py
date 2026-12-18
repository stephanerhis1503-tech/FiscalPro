"""Conferencia somente leitura: DIFAL/FCP documental x E316 x E310 por UF.

Nao substitui a apuracao E310, nao inventa guias/zeros e nao marca
campo ou saldo como comprovado. Os valores de NF-e sao indicativos e
podem exigir ajuste por cancelamentos/devolucoes e outras fontes.
"""
from __future__ import annotations

from collections.abc import Mapping, Iterable
from decimal import Decimal, InvalidOperation
import re

from src.sped.gerador_xml_difal import resumir_difal_nfe


_CAMPOS_RECOLHER_E310 = (
    "VL_RECOL_DIFAL", "DEB_ESP_DIFAL", "VL_RECOL_FCP", "DEB_ESP_FCP",
)


def _decimal_ou_none(valor: object) -> Decimal | None:
    if valor is None or str(valor).strip() == "":
        return None
    try:
        numero = Decimal(str(valor).strip().replace(",", "."))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("Valor DIFAL/E316 nao numerico na conferencia") from exc
    if not numero.is_finite() or numero < 0 or numero != numero.quantize(Decimal("0.01")):
        raise ValueError("Valor DIFAL/E316 invalido na conferencia")
    return numero


def _reais(valor: Decimal) -> str:
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def preparar_conferencia_e310_e316_por_uf(
    *, declaracoes: Mapping[str, object],
    triagens: Iterable[Mapping[str, object]],
    cnpj: str, competencia: str,
) -> dict[str, object]:
    """Calcula somas de evidencia, nao apuracao; sem modificar originais."""
    if (not re.fullmatch(r"\d{14}", cnpj)
            or not re.fullmatch(r"(0[1-9]|1[0-2])/\d{4}", competencia)):
        raise ValueError("CNPJ/competencia invalidos para comparar E310 E316")
    if declaracoes.get("cnpj_empresa") != cnpj or declaracoes.get("competencia") != competencia:
        raise ValueError("Declaracoes E316 de outro CNPJ/competencia")
    itens = declaracoes.get("ufs") or {}
    if not isinstance(itens, Mapping):
        raise ValueError("Mapa de E316 por UF invalido")
    resumo_xml = resumir_difal_nfe(triagens)
    por_uf: dict[str, dict[str, object]] = {}
    totais = {"difal_xml": Decimal("0"), "fcp_xml": Decimal("0"),
              "e316": Decimal("0"), "e310_completo": Decimal("0")}
    for uf in sorted(set(resumo_xml["por_uf"]) | set(itens)):
        dados = itens.get(uf) or {}
        if not isinstance(dados, Mapping):
            raise ValueError(f"{uf}: E316 precisa ser objeto")
        base = resumo_xml["por_uf"].get(uf) or {}
        xml_difal = _decimal_ou_none(base.get("difal_xml_informado")) or Decimal("0")
        xml_fcp = _decimal_ou_none(base.get("fcp_xml_informado")) or Decimal("0")
        e316 = dados.get("e316") or []
        if not isinstance(e316, list):
            raise ValueError(f"{uf}: obrigacoes E316 precisam ser lista")
        soma_e316 = Decimal("0")
        for item in e316:
            if not isinstance(item, Mapping):
                raise ValueError(f"{uf}: E316 malformado")
            valor = _decimal_ou_none(item.get("VL_OR"))
            if valor is None:
                raise ValueError(f"{uf}: E316 sem valor de obrigacao")
            soma_e316 += valor
        e310 = dados.get("e310") or {}
        if not isinstance(e310, Mapping):
            raise ValueError(f"{uf}: E310 precisa ser objeto")
        recolhimentos = [_decimal_ou_none(e310.get(campo)) for campo in _CAMPOS_RECOLHER_E310]
        soma_e310 = sum(recolhimentos, Decimal("0")) if all(v is not None for v in recolhimentos) else None
        por_uf[uf] = {
            "nfe_triadas": int(base.get("quantidade") or 0),
            "difal_xml": f"{xml_difal:.2f}",
            "fcp_xml": f"{xml_fcp:.2f}",
            "qtd_e316": len(e316),
            "total_e316": f"{soma_e316:.2f}",
            "e310_recolher": f"{soma_e310:.2f}" if soma_e310 is not None else None,
            "diferenca_documental_xml_e316": f"{xml_difal + xml_fcp - soma_e316:.2f}",
            "diferenca_e310_e316": (
                f"{soma_e310 - soma_e316:.2f}" if soma_e310 is not None else None
            ),
            "e310_revisado": dados.get("revisado") is True,
        }
        totais["difal_xml"] += xml_difal
        totais["fcp_xml"] += xml_fcp
        totais["e316"] += soma_e316
        if soma_e310 is not None:
            totais["e310_completo"] += soma_e310
    return {
        "cnpj": cnpj, "competencia": competencia, "por_uf": por_uf,
        "totais": {chave: f"{v:.2f}" for chave, v in totais.items()},
        "ufs_sem_e316": [uf for uf, linha in por_uf.items()
                         if linha["qtd_e316"] == 0],
        "ufs_e310_nao_revisado": [uf for uf, linha in por_uf.items()
                                  if not linha["e310_revisado"]],
        "nenhum_campo_foi_alterado": True,
    }


def formatar_conferencia_e310_e316_por_uf(dados: Mapping[str, object]) -> str:
    por_uf = dados["por_uf"]
    totais = dados["totais"]
    linhas = [
        "DIFAL/FCP - CONCILIACAO E310 X E316 X NF-e POR UF (SOMENTE LEITURA)",
        f"CNPJ {dados['cnpj']} | Competencia {dados['competencia']}",
        f"UFs com E310 ainda nao revisado: {len(dados['ufs_e310_nao_revisado'])}",
        "Totais XML (NAO APURADOS): DIFAL " + _reais(Decimal(totais["difal_xml"]))
        + " | FCP " + _reais(Decimal(totais["fcp_xml"])),
        "E316 ja documentados na memoria: " + _reais(Decimal(totais["e316"])),
        "Diferenca indicativa NF-e x E316: " + _reais(
            Decimal(totais["difal_xml"]) + Decimal(totais["fcp_xml"]) -
            Decimal(totais["e316"])
        ),
        "",
        "POR UF - XML informativo | E316 em memoria | E310 a recolher declarado",
    ]
    for uf, item in por_uf.items():
        e310 = (
            _reais(Decimal(item["e310_recolher"]))
            if item["e310_recolher"] is not None
            else "PENDENTE"
        )
        linhas.append(
            f"{uf}: XML {_reais(Decimal(item['difal_xml']) + Decimal(item['fcp_xml']))} "
            f"| {item['qtd_e316']} E316 {_reais(Decimal(item['total_e316']))} "
            f"| E310 {e310} | diferenca XML-E316 "
            f"{_reais(Decimal(item['diferenca_documental_xml_e316']))}"
        )
    linhas.extend((
        "",
        "Os valores dos XMLs sao PRELIMINARES; conferir cancelamentos, "
        "devolucoes, pagamentos/obrigacoes, ajustes, saldos e outras guias.",
        "A obrigacao E316 nao entra no TXT ate que o E310 da UF esteja "
        "completo e revisado. Nao criar E316 nem zeros sem suporte.",
        "Nenhum documento, valor ou credito foi alterado por esta conferencia.",
        "NAO TRANSMITIR A ESCRITURACAO PARCIAL.",
    ))
    return "\n".join(linhas)
