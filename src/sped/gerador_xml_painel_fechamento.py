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


def consolidar_bloqueios_sped_xml(
    previa: Any,
    *,
    cadastro_efd: dict[str, str] | None = None,
    apuracao_icms: ConferenciaICMS | None = None,
) -> dict[str, object]:
    """Agrupa lacunas independentemente; nenhuma fonte equivale ao PVA."""
    fechamento = diagnosticar_pre_fechamento(
        previa, cadastro_efd=cadastro_efd, apuracao_icms=apuracao_icms,
    )
    estrutural = conferir_integridade_documental({
        "documentos": [asdict(doc) for doc in previa.documentos],
        "transportes_d100": [asdict(doc) for doc in previa.transportes_d100],
        "produtos_0200": previa.produtos_0200,
    })
    campos = diagnosticar_campos_txt_rascunho(previa)
    categorias = Counter()
    for item in fechamento.pendencias:
        categorias[item.registro] += 1
    return {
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
        "apto_pva": False,
        "apto_transmitir": False,
    }


def formatar_bloqueios_sped_xml(painel: dict[str, object]) -> str:
    """Resumo simples e acionavel para a aba de pendencias."""
    linhas = [
        "PAINEL UNICO DE PRE-FECHAMENTO - NAO TRANSMITIR",
        f"CNPJ {painel['cnpj']}  Competencia {painel['competencia']}  UF {painel['uf']}",
        f"Pendencias fiscais: {painel['bloqueios_fiscais']}",
        f"Divergencias estruturais detectadas: {painel['bloqueios_estruturais']}",
        f"Ocorrencias de campos pendentes: {painel['campos_pendentes']}",
        "",
        "PENDENCIAS FISCAIS (acao necessaria):",
    ]
    linhas += [
        f"- [{item['registro']}] {item['mensagem']}; acao: {item['proxima_acao']}"
        for item in painel["pendencias_fiscais"]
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
