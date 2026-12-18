"""Resumo da competencia por natureza da operacao - somente conferencia.

Organiza pares NF-e/CT-e e referencias a outras competencias.
Nao atribui data de entrada/prestacao, credito de ICMS nem direito a frete.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
import re


def _map(valor: object) -> Mapping:
    return valor if isinstance(valor, Mapping) else {}


def _sequencia(valor: object) -> list:
    return valor if isinstance(valor, (list, tuple)) else []


def resumir_operacoes_lote(preview: Mapping[str, object]) -> dict[str, object]:
    """Diagnostico nao mutavel de CFOP, chaves, datas e ligacoes C/D."""
    documentos = [_map(x) for x in _sequencia(preview.get("documentos"))]
    transportes = [_map(x) for x in _sequencia(preview.get("transportes_d100"))]
    competencia = str(preview.get("competencia") or "")
    mes_ano = re.fullmatch(r"(0[1-9]|1[0-2])/(20\d{2})", competencia)
    periodo_chave = (mes_ano[2][2:] + mes_ano[1]) if mes_ano else ""

    chaves_nfe = {
        str(doc.get("chave") or "") for doc in documentos
        if str(doc.get("chave") or "")
    }
    chaves_cte = {
        str(doc.get("chave") or "") for doc in transportes
        if str(doc.get("chave") or "")
    }
    referencias_cte = defaultdict(set)
    for doc in transportes:
        for ref in _sequencia(doc.get("nfe_referenciadas")):
            chave_ref = str(ref or "")
            if chave_ref:
                referencias_cte[chave_ref].add(str(doc.get("chave") or ""))

    entradas = []
    saidas = []
    referenciadas_fora = set()
    referencias_outro_periodo = set()
    agrupamento = {"0": defaultdict(lambda: {"quantidade": 0, "com_cte": 0,
                                               "sem_cte": 0, "sem_data": 0}),
                   "1": defaultdict(lambda: {"quantidade": 0, "com_cte": 0,
                                               "sem_cte": 0, "sem_data": 0})}
    for doc in documentos:
        c100 = _map(doc.get("c100"))
        sentido = str(c100.get("IND_OPER") or "")
        if sentido not in ("0", "1"):
            continue
        chave = str(doc.get("chave") or "")
        if sentido == "0":
            entradas.append(doc)
        else:
            saidas.append(doc)
        cfops = {
            str(c190.get("CFOP") or "")
            for item in _sequencia(doc.get("c190"))
            if (c190 := _map(item)).get("CFOP")
        }
        cfop = next(iter(cfops)) if len(cfops) == 1 else "MULTIPLOS_OU_AUSENTES"
        resumo = agrupamento[sentido][cfop]
        resumo["quantidade"] += 1
        if sentido == "0":
            if not str(c100.get("DT_E_S") or "").strip():
                resumo["sem_data"] += 1
        elif chave in referencias_cte:
            resumo["com_cte"] += 1
        else:
            resumo["sem_cte"] += 1
        for ref in _sequencia(doc.get("referencias_nfe")):
            ref = str(ref or "")
            if not ref:
                continue
            if ref not in chaves_nfe:
                referenciadas_fora.add(ref)
            if periodo_chave and len(ref) == 44 and ref[2:6] != periodo_chave:
                referencias_outro_periodo.add(ref)

    sem_data_cte = sum(
        not str(_map(doc.get("d100")).get("DT_A_P") or "").strip()
        for doc in transportes
    )
    nfe_saida_com_cte = sum(
        str(doc.get("chave") or "") in referencias_cte
        for doc in saidas
    )
    def grupos(sentido: str) -> list[dict[str, object]]:
        return [
            {"cfop": cfop, **dict(valores)}
            for cfop, valores in sorted(agrupamento[sentido].items())
        ]
    return {
        "tipo": "RESUMO_OPERACOES_XML_LEITURA",
        "cnpj": str(preview.get("cnpj") or ""),
        "competencia": competencia,
        "uf": str(preview.get("uf") or ""),
        "documentos_total": len(documentos),
        "nfe_entradas": len(entradas),
        "nfe_saidas": len(saidas),
        "ctes_identificados": len(transportes),
        "nfe_saida_com_cte": nfe_saida_com_cte,
        "nfe_saida_sem_cte": len(saidas) - nfe_saida_com_cte,
        "nfe_entrada_sem_data": sum(
            not str(_map(d.get("c100")).get("DT_E_S") or "").strip()
            for d in entradas
        ),
        "cte_sem_data": sem_data_cte,
        "referencias_fora_lote": len(referenciadas_fora),
        "referencias_outro_periodo": len(referencias_outro_periodo),
        "chaves_nfe_duplicadas": len(documentos) - len(chaves_nfe),
        "chaves_cte_duplicadas": len(transportes) - len(chaves_cte),
        "saidas_por_cfop": grupos("1"),
        "entradas_por_cfop": grupos("0"),
        "credito_apropriado": False,
        "datas_confirmadas_automaticamente": False,
        "apto_transmitir": False,
    }


def formatar_resumo_operacoes_lote(resumo: Mapping[str, object]) -> str:
    if not resumo.get("documentos_total") and not resumo.get("ctes_identificados"):
        return "RESUMO POR OPERACAO: sem NF-e ou CT-e nesta previa."
    linhas = [
        "CONFERENCIA POR OPERACAO (LEITURA; NAO TRANSMITIR)",
        f"NF-e: {resumo['documentos_total']} "
        f"({resumo['nfe_entradas']} entradas / {resumo['nfe_saidas']} saidas); "
        f"CT-e: {resumo['ctes_identificados']}.",
        f"Datas efetivas pendentes: C100 entradas {resumo['nfe_entrada_sem_data']}; "
        f"D100 CT-e {resumo['cte_sem_data']}.",
        "SAIDAS POR CFOP - vinculo documental do CT-e, nao requisito automatico:",
    ]
    for item in resumo["saidas_por_cfop"]:
        linhas.append(
            f"- {item['cfop']}: {item['quantidade']} NF-e; "
            f"{item['com_cte']} com CT-e; {item['sem_cte']} sem vinculo no lote."
        )
    linhas.append("ENTRADAS POR CFOP - data de entrada ainda a conferir:")
    for item in resumo["entradas_por_cfop"]:
        linhas.append(
            f"- {item['cfop']}: {item['quantidade']} NF-e; "
            f"{item['sem_data']} DT_E_S pendentes."
        )
    linhas.extend((
        f"Referencias fora do lote: {resumo['referencias_fora_lote']} chaves; "
        f"de outras competencias: {resumo['referencias_outro_periodo']}.",
        "CFOP 5949/6905 e outras operacoes logisticas: conferir natureza, "
        "vinculo documental e modalidade de transporte antes de exigir CT-e.",
        "Nenhuma data ou credito de CT-e e apropriado por este painel.",
        "Avaliacao fiscal, completude documental e E110 continuam pendentes.",
    ))
    return "\n".join(linhas)
