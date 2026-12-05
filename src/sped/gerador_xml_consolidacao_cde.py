"""Consolidacao das correcoes assistidas com auditoria C/D/E.

O XML e a previa originais permanecem intactos. O comparativo mostra
achados que desapareceram da auditoria PRELIMINAR, nao homologacao fiscal.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping

from src.sped.gerador_xml_auditoria_cde import auditar_registros_cde
from src.sped.gerador_xml_correcoes_cde import aplicar_correcoes_cde
from src.sped.gerador_xml_txt_rascunho import _dados


def _identificador(achado: Mapping[str, str]) -> tuple[str, str, str, str, str]:
    return (
        str(achado.get("registro", "")),
        str(achado.get("chave", "")),
        str(achado.get("campo", "")),
        str(achado.get("codigo", "")),
        str(achado.get("classificacao", "")),
    )


def consolidar_auditoria_com_correcoes(
    preview: object,
) -> tuple[dict[str, object], dict[str, object]]:
    """Concilia achados antes/depois, sempre em COPIA e sem alterar fontes."""
    origem = _dados(preview)
    corrigida, resultado = aplicar_correcoes_cde(
        origem, origem.get("correcoes_cde_documentadas"),
    )
    antes = auditar_registros_cde(origem)
    depois = auditar_registros_cde(corrigida)

    # Contador, em vez de set, preserva ocorrencias repetidas do mesmo
    # codigo/campo em grupos analiticos diferentes da mesma chave.
    restantes = Counter(_identificador(x) for x in depois["achados"])
    sumiram: list[dict[str, str]] = []
    for item in antes["achados"]:
        chave = _identificador(item)
        if restantes[chave]:
            restantes[chave] -= 1
        else:
            sumiram.append(dict(item))

    anteriores = Counter(_identificador(x) for x in antes["achados"])
    novos: list[dict[str, str]] = []
    for item in depois["achados"]:
        chave = _identificador(item)
        if anteriores[chave]:
            anteriores[chave] -= 1
        else:
            novos.append(dict(item))

    relatorio = {
        "tipo": "CONSOLIDACAO_CDE_SOMENTE_LEITURA_NAO_TRANSMITIR",
        "cnpj": origem["cnpj"],
        "competencia": origem["competencia"],
        "correcoes_declaradas": resultado["total_declaradas"],
        "correcoes_aplicadas_memoria": resultado["quantidade_aplicadas"],
        "correcoes_bloqueadas": resultado["quantidade_bloqueadas"],
        "detalhes_correcoes_bloqueadas": resultado["bloqueadas"],
        "achados_originais": antes["total_achados"],
        "achados_remanescentes": depois["total_achados"],
        "bloqueios_remanescentes": depois["bloqueios"],
        "revisoes_remanescentes": depois["para_revisar"],
        "achados_ausentes_apos_correcao": sumiram,
        "achados_novos_apos_correcao": novos,
        "achados_por_registro": depois["por_registro"],
        "pendencias_remanescentes": depois["achados"],
        "auditoria_corrigida": depois,
        "apto_pva": False,
        "apto_transmitir": False,
    }
    return corrigida, relatorio


def formatar_consolidacao_cde(relatorio: Mapping[str, object]) -> str:
    """Apresenta pendencias por chave/registro/campo com foco no proximo passo."""
    linhas = [
        "CONSOLIDACAO DA AUDITORIA C/D/E - SOMENTE CONFERENCIA",
        f"CNPJ {relatorio['cnpj']} | Competencia {relatorio['competencia']}",
        f"Correcoes documentadas: {relatorio['correcoes_declaradas']}",
        f"Aplicadas somente na memoria: {relatorio['correcoes_aplicadas_memoria']}",
        f"Bloqueadas por divergencia: {relatorio['correcoes_bloqueadas']}",
        f"Achados da previa original: {relatorio['achados_originais']}",
        f"Achados da memoria corrigida: {relatorio['achados_remanescentes']}",
        f"Bloqueios ainda abertos: {relatorio['bloqueios_remanescentes']}",
        f"Revisoes ainda abertas: {relatorio['revisoes_remanescentes']}",
        f"Achados ausentes na reauditoria: {len(relatorio['achados_ausentes_apos_correcao'])}",
        "",
        "CORRECOES BLOQUEADAS (EXIGEM NOVA EVIDENCIA):",
    ]
    for item in relatorio["detalhes_correcoes_bloqueadas"]:
        linhas.append(
            f"- {item['registro']} / {item['chave']} / "
            f"{item['campo']}: {item['motivo']}"
        )
    if not relatorio["detalhes_correcoes_bloqueadas"]:
        linhas.append("- Nenhuma.")
    linhas += ["", "ACHADOS QUE NAO APARECEM MAIS NA REAUDITORIA:"]
    for item in relatorio["achados_ausentes_apos_correcao"]:
        linhas.append(
            f"- {item['registro']}.{item['campo'] or 'GERAL'} / "
            f"{item['chave'] or 'SEM CHAVE'}: {item['codigo']}"
        )
    if not relatorio["achados_ausentes_apos_correcao"]:
        linhas.append("- Nenhum.")
    linhas += ["", "PENDENCIAS AINDA ABERTAS POR DOCUMENTO:"]
    # Ordenar para exibir bloqueios antes das revisoes.
    pendencias = sorted(
        relatorio["pendencias_remanescentes"],
        key=lambda x: (
            0 if x["classificacao"] == "BLOQUEIO" else 1,
            x["registro"], x["chave"], x["campo"], x["codigo"],
        ),
    )
    for item in pendencias:
        linhas.append(
            f"- [{item['classificacao']}] {item['registro']}."
            f"{item['campo'] or 'GERAL'} | {item['chave'] or 'SEM CHAVE'}: "
            f"{item['detalhe']}"
        )
    if not pendencias:
        linhas.append("- Nenhuma pendencia C/D/E nesta auditoria parcial.")
    linhas += [
        "",
        "Alteracoes nao atingem XML original, creditos no E110 ou a EFD transmitivel.",
        "Ainda sao necessarios conciliacao fiscal completa e teste oficial no PVA.",
    ]
    return "\n".join(linhas)
