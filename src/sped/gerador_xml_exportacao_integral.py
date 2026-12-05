"""Montagem integral do TXT em memoria com bloqueio fiscal explicito.

Nunca salva campos de XML nao aprovados como EFD pronta. O gate nao
substitui validacao de leiaute pelo PVA ou reconciliacao fiscal.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from pathlib import Path

from src.sped.gerador_xml_montagem_integrada import diagnosticar_montagem_integrada
from src.sped.gerador_xml_estrutura_efd import diagnosticar_estrutura_efd
from src.sped.gerador_xml_txt_rascunho import _dados


def preparar_exportacao_integral(previa: object) -> dict[str, object]:
    """Consolida exigencias reais; nao mascara falta documental com zero."""
    dados = _dados(previa)
    montagem = diagnosticar_montagem_integrada(previa)
    linhas = list(montagem.get("_registros_candidatos_internos") or ())
    bloqueios: list[dict[str, str]] = []
    vistos: set[tuple[str, str]] = set()

    def exigir(codigo: str, grupo: str, detalhe: str) -> None:
        identidade = (codigo, detalhe)
        if identidade not in vistos:
            vistos.add(identidade)
            bloqueios.append({"codigo": codigo, "grupo": grupo, "detalhe": detalhe})

    # Nunca inferir completude do lote a partir do conjunto XML apresentado.
    exigir("CONCILIACAO_EXTERNA_PENDENTE", "C/D",
           "Completude de NF-e, CT-e, devolucoes, referencias e eventos "
           "precisa ser conciliada com fontes externas.")
    catalogo = dados.get("diagnostico_catalogo") or {}
    if not catalogo.get("catalogo_homologado"):
        exigir("CATALOGO_FISCAL_PENDENTE", "0200",
               "Cadastro interno, NCM/CEST, unidade e estoque nao homologados.")
    for item in montagem["pendencias"]:
        codigo = str(item["codigo"])
        # Pendencia generica de PVA e intrinsicamente posterior a exportacao,
        # mas nunca significa que o TXT esta validado ou transmitivel.
        if codigo == "PVA_NAO_EXECUTADO":
            continue
        exigir(codigo, str(item["grupo"]), str(item["detalhe"]))

    # Confirmacao E110 so esta documentada quando ha evidencia individual.
    confirmacoes = dados.get("confirmacoes_apuracao") or {}
    campos = confirmacoes.get("campos_e110_documentados") or {}
    if "VL_SLD_CREDOR_ANT" not in campos:
        exigir("SALDO_ANTERIOR_SEM_EVIDENCIA", "E110",
               "Declaracao do saldo credor anterior exige referencia ao "
               "registro E110 da competencia anterior.")
    if not linhas:
        exigir("ESTRUTURA_INTEGRAL_INCOMPLETA", "0/9",
               "Faltam blocos obrigatorios ou seus registros detalhados.")
    else:
        diagnostico = diagnosticar_estrutura_efd(linhas)
        for achado in diagnostico["achados"]:
            exigir("ESTRUTURA_" + str(achado["codigo"]), str(achado["bloco"]),
                   str(achado["detalhe"]))

    # A montagem nao verifica todos os campos/ordem de cada tipo pelo PVA.
    # Sao necessarias verificacoes oficiais antes de permitir exportacao
    # como EFD completa, inclusive regras estaduais e eventos.
    por_grupo = Counter(b["grupo"] for b in bloqueios)
    return {
        "tipo": "PRE_VALIDACAO_EXPORTACAO_INTEGRAL_NAO_HOMOLOGADA",
        "cnpj": str(dados["cnpj"]),
        "competencia": str(dados["competencia"]),
        "uf": str(dados["uf"]),
        "linhas_estruturais_candidatas": len(linhas),
        "tipos_registros": dict(sorted(Counter(
            linha.split("|")[1] for linha in linhas
        ).items())),
        "pendencias": bloqueios,
        "total_pendencias": len(bloqueios),
        "pendencias_por_grupo": dict(sorted(por_grupo.items())),
        "estruturalmente_montado": bool(linhas),
        "apto_exportar_efd_definitiva": False,
        "apto_pva": False,
        "apto_transmitir": False,
    }


def formatar_pre_validacao_integral(relatorio: Mapping[str, object]) -> str:
    """Checklist em ordem de execucao, sem imprimir dados pessoais."""
    linhas = [
        "GERADOR SPED FISCAL - FECHAMENTO DA EXPORTACAO",
        f"CNPJ {relatorio['cnpj']} | {relatorio['competencia']} | UF {relatorio['uf']}",
        f"Linhas estruturais candidatas: {relatorio['linhas_estruturais_candidatas']}",
        f"Pendencias para TXT definitivo: {relatorio['total_pendencias']}",
        "A montagem estrutural nao e validacao fiscal nem PVA.",
        "ATENCAO: NAO EXPORTAR EFD COMPLETA ENQUANTO HOUVER PENDENCIAS.",
        "",
    ]
    grupos = ("C/D", "D190", "E110", "E", "0200", "0/9", "B/G/H/K/1",
              "CAMPOS", "ESTRUTURA", "GERAL")
    pendencias = list(relatorio["pendencias"])
    indice = {g: i for i, g in enumerate(grupos)}
    pendencias.sort(key=lambda item: (
        indice.get(item["grupo"], 100), item["grupo"], item["codigo"]
    ))
    for item in pendencias:
        linhas.append(f"- [{item['grupo']}] {item['codigo']}: {item['detalhe']}")
    linhas.extend((
        "",
        "PROXIMO PASSO: resolver pendencias fiscais, confrontar com escrituracao",
        "completa e validar oficialmente no PVA antes de qualquer transmissao.",
    ))
    return "\n".join(linhas)


def salvar_txt_efd_definitiva(previa: object, destino: str | Path) -> Path:
    """Bloqueia gravacao de arquivo com aparencia de EFD valida."""
    relatorio = preparar_exportacao_integral(previa)
    raise ValueError(
        "TXT definitivo indisponivel: a validacao oficial de todos os "
        "registros, regras fiscais e completude documental ainda nao foi "
        "implementada. Pendencias na pre-validacao: "
        + str(relatorio["total_pendencias"])
        + ". Consulte Fechamento da exportacao."
    )
