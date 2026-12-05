"""Resumo por trajeto dos CT-e: somente conferencia, sem homologacao fiscal."""
from __future__ import annotations

from collections import Counter
from decimal import Decimal, InvalidOperation
from typing import Iterable

from src.sped.gerador_xml_cte import PreviaCTe
from src.sped.gerador_xml_inventario import DocumentoXML


def _valor(raw: object) -> Decimal:
    try:
        numero = Decimal(str(raw))
        if not numero.is_finite() or numero < 0:
            raise ValueError("Valor de CT-e invalido")
        return numero
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError("Valor documental do CT-e nao confirmado") from exc


def consolidar_trajetos_cte(
    ctes: Iterable[PreviaCTe],
    inventario: Iterable[DocumentoXML] | None = None,
) -> dict[str, object]:
    """Compara CFOP candidato e UF inicial/final extraidas dos XMLs.

    A compatibilidade do CFOP com o trajeto nao autoriza credito, CST, base,
    E110, homologacao fiscal, geracao final nem transmissao.
    """
    documentos = list(ctes)
    if len({d.chave for d in documentos}) != len(documentos):
        raise ValueError("CT-e duplicado no resumo")
    mapa: dict[str, DocumentoXML] = {}
    for item in inventario or ():
        if item.modelo != "57":
            continue
        if item.chave in mapa:
            raise ValueError("CT-e duplicado no inventario XML")
        mapa[item.chave] = item

    trajetos: dict[str, dict[str, object]] = {}
    compativeis = divergentes = sem_uf = mesmo_municipio = 0
    sem_cst = sem_base = sem_icms = 0

    for d in documentos:
        xml = mapa.get(d.chave)
        inicio = str(xml.uf_inicio_prestacao or "") if xml else ""
        fim = str(xml.uf_fim_prestacao or "") if xml else ""
        rota = f"{inicio} -> {fim}" if inicio and fim else "UF PENDENTE"
        c190 = d.d190[0] if len(d.d190) == 1 else {}
        cfop = str(c190.get("CFOP") or "")
        if not inicio or not fim or not cfop:
            sem_uf += 1
        elif cfop == ("1353" if inicio == fim else "2353"):
            compativeis += 1
        else:
            divergentes += 1
        cidade_ini = str(d.d100.get("COD_MUN_ORIG") or "")
        cidade_fim = str(d.d100.get("COD_MUN_DEST") or "")
        if cidade_ini and cidade_ini == cidade_fim:
            mesmo_municipio += 1

        if not str(c190.get("CST_ICMS") or "").isdigit():
            sem_cst += 1
        if (not _confirmado(d.d100.get("VL_BC_ICMS")) or
                not _confirmado(c190.get("VL_BC_ICMS"))):
            sem_base += 1
        if (not _confirmado(d.d100.get("VL_ICMS")) or
                not _confirmado(c190.get("VL_ICMS"))):
            sem_icms += 1

        if rota not in trajetos:
            trajetos[rota] = {
                "qtd_ctes": 0, "frete": Decimal("0"),
                "icms_xml": Decimal("0"), "cfops": Counter(),
            }
        reg = trajetos[rota]
        reg["qtd_ctes"] += 1
        reg["frete"] += _valor(d.d100.get("VL_DOC"))
        reg["icms_xml"] += _valor(d.icms_destacado_xml)
        reg["cfops"][cfop or "PENDENTE"] += 1

    return {
        "tipo": "RESUMO_CTE_TRAJETO_SOMENTE_CONFERENCIA",
        "qtd_ctes": len(documentos),
        "cfops_compativeis": compativeis,
        "cfops_divergentes": divergentes,
        "cfops_sem_uf_confirmada": sem_uf,
        "mesmo_municipio": mesmo_municipio,
        "cst_nao_homologado": sem_cst,
        "base_nao_homologada": sem_base,
        "icms_nao_homologado": sem_icms,
        "por_trajeto": {
            rota: {
                "qtd_ctes": reg["qtd_ctes"],
                "frete_documental": f"{reg['frete']:.2f}",
                "icms_destacado_xml": f"{reg['icms_xml']:.2f}",
                "cfops_candidatos": dict(sorted(reg["cfops"].items())),
            } for rota, reg in sorted(trajetos.items())
        },
        "credito_apropriado": None,
        "apto_pva": False,
        "apto_transmitir": False,
    }


def _confirmado(value: object) -> bool:
    try:
        _valor(value)
        return True
    except ValueError:
        return False


def formatar_resumo_trajetos_cte(resumo: dict[str, object]) -> str:
    linhas = [
        "RESUMO DE TRAJETOS CT-e - CONFERENCIA, NAO HOMOLOGACAO",
        f"CFOP compativel com trajeto: {resumo['cfops_compativeis']} de {resumo['qtd_ctes']}",
        f"CFOP divergente: {resumo['cfops_divergentes']} | UF pendente: {resumo['cfops_sem_uf_confirmada']}",
        "Trajeto | Qtd | CFOP(s) candidato(s) | Frete | ICMS destacado no XML",
    ]
    for rota, reg in resumo["por_trajeto"].items():
        cfops = ", ".join(f"{cfop} ({qtd})" for cfop, qtd in reg["cfops_candidatos"].items())
        linhas.append(
            f"{rota} | {reg['qtd_ctes']} | {cfops} | "
            f"R$ {reg['frete_documental'].replace('.', ',')} | "
            f"R$ {reg['icms_destacado_xml'].replace('.', ',')}"
        )
    linhas.extend([
        "",
        "PENDENCIAS QUE A COMPATIBILIDADE DE CFOP NAO RESOLVE:",
        f"- CT-e com CST nao homologado: {resumo['cst_nao_homologado']}",
        f"- CT-e com base D100/D190 nao homologada: {resumo['base_nao_homologada']}",
        f"- CT-e com ICMS D100/D190 nao homologado: {resumo['icms_nao_homologado']}",
        "Conferir tomador efetivo, desconto nos repasses, tributacao da mercadoria,",
        "vedacoes ou estornos e a documentacao do credito antes de qualquer lancamento.",
        "NENHUM CREDITO E110 FOI APROPRIADO OU TXT LIBERADO.",
    ])
    return "\n".join(linhas)
