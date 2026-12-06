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
    linhas_fiscais = montagem.get("linhas_blocos_fiscais") or {}
    # Mostrar progresso verdadeiro: 0 linhas de EFD integral nao significa
    # que a montagem dos blocos 0/C/D/E foi perdida.
    total_fiscais = sum(int(linhas_fiscais.get(x, 0)) for x in ("0", "C", "D", "E"))
    grupos_prioridade = {
        "DOCUMENTOS": ("CONCILIACAO_EXTERNA_PENDENTE",),
        "CTE_TRIBUTACAO": ("D190", "D100/D190"),
        "E110_APURACAO": ("E110",),
        "DIFAL": ("C101/E300", "E300/E310/E316", "DIFAL/FCP"),
        "BLOCOS": ("B/G/H/K/1", "0/9", "ESTRUTURA"),
        "CADASTRO": ("0200", "0150", "0190"),
        "AJUSTES_E": ("E111", "E116", "E110/E111", "E110/E116"),
    }
    resumo_pendencias = {}
    for categoria, grupos in grupos_prioridade.items():
        if categoria == "DOCUMENTOS":
            qtd = sum(x["codigo"] in grupos for x in bloqueios)
        else:
            qtd = sum(x["grupo"] in grupos for x in bloqueios)
        resumo_pendencias[categoria] = qtd
    return {
        "tipo": "PRE_VALIDACAO_EXPORTACAO_INTEGRAL_NAO_HOMOLOGADA",
        "cnpj": str(dados["cnpj"]),
        "competencia": str(dados["competencia"]),
        "uf": str(dados["uf"]),
        "linhas_estruturais_candidatas": len(linhas),
        "linhas_fiscais_parciais": total_fiscais,
        "linhas_fiscais_por_bloco": dict(linhas_fiscais),
        "resumo_frentes": resumo_pendencias,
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
    """Resumo acionavel sem repetir 80 linhas de apontamentos por campo."""
    frentes = relatorio.get("resumo_frentes") or {}
    linhas = [
        "GERADOR SPED FISCAL - FECHAMENTO DA EXPORTACAO",
        f"CNPJ {relatorio['cnpj']} | {relatorio['competencia']} | UF {relatorio['uf']}",
        f"Linhas fiscais 0/C/D/E ja montadas: {relatorio.get('linhas_fiscais_parciais', 0)}",
        f"Linhas estruturais candidatas para EFD integral: {relatorio['linhas_estruturais_candidatas']}",
        f"Ocorrencias tecnicas totais (inclui apontamentos repetidos): {relatorio['total_pendencias']}",
        "Somente conferencia; ainda NAO e TXT valido para PVA.",
        "",
        "FRENTES PRIORITARIAS:",
        f"- Conciliacao completa de NF-e, CT-e e eventos: {frentes.get('DOCUMENTOS', 0)}",
        f"- CT-e / D190: {frentes.get('CTE_TRIBUTACAO', 0)} ocorrencia(s), revisar tratamento fiscal",
        f"- ICMS proprio / E110: {frentes.get('E110_APURACAO', 0)} ocorrencia(s)",
        f"- DIFAL/FCP por UF: {frentes.get('DIFAL', 0)} ocorrencia(s)",
        f"- Blocos complementares e encerramentos: {frentes.get('BLOCOS', 0)} ocorrencia(s)",
        f"- Cadastro de itens/unidades/participantes: {frentes.get('CADASTRO', 0)} ocorrencia(s)",
        f"- Ajustes e obrigacoes E111/E116: {frentes.get('AJUSTES_E', 0)} ocorrencia(s)",
        "",
        "O detalhe por campo e chave permanece nas abas Auditoria C/D/E,",
        "Aplicabilidade, E110, DIFAL e CT-e / Credito.",
        "Nao presumir credito, ausencia de movimento ou saldo zero.",
        "Nao importar este rascunho no PVA ou transmitir.",
    ]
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
