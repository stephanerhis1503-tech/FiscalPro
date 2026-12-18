"""Painel unico de bloqueios EFD para revisao, nunca autorizacao de TXT.

Consolida os diagnosticos de integridade, campos e pre-fechamento sem
duplicar regras tributarias ou preencher dados indisponiveis.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict
from typing import Any

from src.sped.gerador_xml_fechamento import diagnosticar_pre_fechamento
from src.sped.gerador_xml_integridade import conferir_integridade_documental
from src.sped.gerador_xml_txt_rascunho import diagnosticar_campos_txt_rascunho
from src.sped.gerador_xml_apuracao import ConferenciaICMS
from src.sped.gerador_xml_aplicabilidade_blocos import analisar_aplicabilidade_blocos
from src.sped.gerador_xml_consolidacao_cde import consolidar_auditoria_com_correcoes
from src.sped.gerador_xml_triagem_pendencias import triagem_prioritaria_efd


def consolidar_bloqueios_sped_xml(
    previa: Any,
    *,
    cadastro_efd: dict[str, str] | None = None,
    apuracao_icms: ConferenciaICMS | None = None,
    aplicabilidade: dict[str, object] | None = None,
) -> dict[str, object]:
    """Agrupa lacunas independentemente; nenhuma fonte equivale ao PVA."""
    memoria_aplicabilidade = aplicabilidade or analisar_aplicabilidade_blocos(
        cnpj=previa.cnpj, competencia=previa.competencia, uf=previa.uf,
        declaracoes=getattr(previa, "confirmacoes_aplicabilidade", None),
    )
    fechamento = diagnosticar_pre_fechamento(
        previa, cadastro_efd=cadastro_efd, apuracao_icms=apuracao_icms,
        aplicabilidade_blocos_conferida=memoria_aplicabilidade["revisao_completa"],
        blocos_com_escrituracao_pendente=tuple(
            memoria_aplicabilidade["blocos_com_registros_a_escriturar"]
        ),
    )
    corrigida, consolidacao_cde = consolidar_auditoria_com_correcoes(previa)
    estrutural = conferir_integridade_documental(corrigida)
    campos = diagnosticar_campos_txt_rascunho(corrigida)
    categorias = Counter()
    for item in fechamento.pendencias:
        categorias[item.registro] += 1
    painel = {
        "tipo": "PAINEL_PRE_FECHAMENTO_SPED_XML",
        "cnpj": previa.cnpj,
        "competencia": previa.competencia,
        "uf": previa.uf,
        "bloqueios_fiscais": fechamento.qtd_bloqueios,
        "bloqueios_estruturais": estrutural["quantidade_achados"],
        "campos_pendentes": sum(campos["campos_a_conferir"].values()),
        "categorias": dict(sorted(categorias.items())),
        "pendencias_fiscais": [asdict(x) for x in fechamento.pendencias],
        "pendencias_estruturais": estrutural["achados"],
        "pendencias_campos": campos["campos_a_conferir"],
        "auditoria_cde": consolidacao_cde,
        "blocos_aplicabilidade_pendentes": list(memoria_aplicabilidade["blocos_pendentes"]),
        "blocos_a_escriturar": list(memoria_aplicabilidade["blocos_com_registros_a_escriturar"]),
        "apto_pva": False,
        "apto_transmitir": False,
    }
    painel["triagem_prioritaria"] = triagem_prioritaria_efd(previa, painel)
    return painel


def formatar_bloqueios_sped_xml(painel: dict[str, object]) -> str:
    """Resumo simples e acionavel para a aba de pendencias."""
    linhas = [
        "PAINEL UNICO DE PRE-FECHAMENTO - NAO TRANSMITIR",
        f"CNPJ {painel['cnpj']}  Competencia {painel['competencia']}  UF {painel['uf']}",
        f"Pendencias fiscais: {painel['bloqueios_fiscais']}",
        f"Divergencias estruturais detectadas: {painel['bloqueios_estruturais']}",
        f"Ocorrencias de campos pendentes: {painel['campos_pendentes']}",
        f"Correcoes C/D aplicadas somente na memoria: {painel['auditoria_cde']['correcoes_aplicadas_memoria']}",
        f"Correcoes C/D bloqueadas: {painel['auditoria_cde']['correcoes_bloqueadas']}",
        f"Bloqueios da auditoria C/D/E: {painel['auditoria_cde']['bloqueios_remanescentes']}",
        "Blocos aguardando revisao: " + (", ".join(painel["blocos_aplicabilidade_pendentes"]) or "nenhum"),
        "Blocos com escrituracao pendente: " + (", ".join(painel["blocos_a_escriturar"]) or "nenhum"),
        "",
        "PENDENCIAS FISCAIS (acao necessaria):",
    ]
    linhas += [
        f"- [{item['registro']}] {item['mensagem']}; acao: {item['proxima_acao']}"
        for item in painel["pendencias_fiscais"]
    ]
    linhas += ["", "CORRECOES C/D QUE PRECISAM SER REVISADAS:"]
    linhas += [
        f"- [{item['registro']}] {item['chave']} {item['campo']}: {item['motivo']}"
        for item in painel["auditoria_cde"]["detalhes_correcoes_bloqueadas"]
    ]
    linhas += ["", "DIVERGENCIAS ESTRUTURAIS:"]
    linhas += [
        f"- [{item['registro']}] {item['codigo']}: {item['detalhe']} ({item['chave']})"
        for item in painel["pendencias_estruturais"]
    ]
    linhas += ["", "CAMPOS A CONFERIR:"]
    linhas += [
        f"- {campo}: {qtd} ocorrencia(s)"
        for campo, qtd in painel["pendencias_campos"].items()
    ]
    linhas.append("A ausencia de apontamentos nesta tela NAO autoriza gerar ou transmitir a EFD.")
    return "\n".join(linhas)
