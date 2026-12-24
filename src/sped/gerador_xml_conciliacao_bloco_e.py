"""Conferencia consolidada de E110/E111/E116, sem fechar ou transmitir EFD.

Conserva campos sem evidencia como pendentes. A conferencia interna nao
substitui fontes documentais, regras da UF, blocos adicionais ou PVA.
"""
from __future__ import annotations

from collections.abc import Mapping

from src.sped.gerador_xml_apuracao import CAMPOS_E110, conferir_apuracao_icms
from src.sped.gerador_xml_e111_e116 import preparar_e111_e116


def diagnosticar_conciliacao_bloco_e(
    *, cnpj: str, competencia: str,
    campos_e110: Mapping[str, object] | None,
    campos_documentados: set[str] | frozenset[str] | None,
    declaracoes_e111_e116: Mapping[str, object] | None = None,
    transferencia_credito_revisada: bool = False,
    documentos_conciliados: bool = False,
) -> dict[str, object]:
    """Calcula memoria somente quando cada um dos 11 campos base foi documentado."""
    informados = campos_e110 or {}
    if not isinstance(informados, Mapping):
        raise ValueError("E110 precisa ser um mapa de campos")
    documentados = set(campos_documentados or ())
    if documentados - set(CAMPOS_E110):
        raise ValueError("Campo documentado desconhecido no E110")
    memoria = conferir_apuracao_icms(
        informados, documentados,
        transferencia_credito_revisada=transferencia_credito_revisada,
        documentos_conciliados=documentos_conciliados,
    )
    # O motor de ajuste fiscal nao autoriza credito ou ausencia de ajustes.
    e111_e116 = preparar_e111_e116(
        confirmacoes=declaracoes_e111_e116,
        registro_e110={
            **memoria.campos_confirmados,
            **({
                "VL_ICMS_RECOLHER": memoria.icms_a_recolher,
            } if memoria.icms_a_recolher is not None else {}),
        },
        cnpj=cnpj, competencia=competencia,
    )
    pendencias: list[str] = []
    pendencias.extend(f"E110.{campo}: SEM COMPROVACAO" for campo in memoria.campos_pendentes)
    if memoria.situacao != "MEMORIA_CONFERIDA":
        pendencias.append("E110: MEMORIA FISCAL NAO HOMOLOGADA")
    pendencias.extend(
        f"{x['codigo']}: {x['mensagem']}" for x in e111_e116["pendencias"]
    )
    # A inexistencia de pendencias nesta rotina nao comprova completude da EFD.
    return {
        "tipo": "CONCILIACAO_BLOCO_E_PRELIMINAR",
        "e110": memoria.como_dict(),
        "e111_e116": e111_e116,
        "pendencias": pendencias,
        "qtd_pendencias": len(pendencias),
        "apto_pva": False,
        "apto_transmitir": False,
    }


def formatar_conciliacao_bloco_e(diagnostico: Mapping[str, object]) -> str:
    """Resumo para exibicao, sem exibir ICMS a recolher quando nao conferido."""
    memoria = diagnostico["e110"]
    ajustes = diagnostico["e111_e116"]
    linhas = [
        "CONCILIACAO BLOCO E - PRELIMINAR / NAO TRANSMITIR",
        "E110: " + str(memoria["situacao"]),
        "Campos E110 com comprovacao: " + str(len(memoria["campos_confirmados"])) + "/11",
        "E111 documentados/revisados: " + str(len(ajustes["registros_e111_candidatos"])),
        "E116 documentados/revisados: " + str(len(ajustes["registros_e116_candidatos"])),
        "ICMS a recolher: " + (
            "R$ " + memoria["icms_a_recolher"].replace(".", ",")
            if memoria["icms_a_recolher"] is not None else "NAO APURADO"
        ),
        "Pendencias: " + str(diagnostico["qtd_pendencias"]),
        *("- " + p for p in diagnostico["pendencias"]),
        "Nenhum resultado desta rotina libera arquivo para PVA ou transmissao.",
    ]
    return "\n".join(linhas)
