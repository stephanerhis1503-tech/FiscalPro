"""Montagem estrutural de blocos auxiliares sem inferir ausencia de movimento.

Nao e gerador de EFD transmitivel. Emite linhas estruturais candidatas
somente quando a aplicabilidade foi revista ou decorre da regra do Bloco B
fora do DF. Os demais dados devem vir de escrituração apropriada.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from src.sped.gerador_xml_aplicabilidade_blocos import (
    analisar_aplicabilidade_blocos,
)
from src.sped.gerador_xml_bloco9_memoria import memorizar_bloco_9
from src.sped.gerador_xml_estrutura_efd import diagnosticar_estrutura_efd

# Guia Pratico 3.2.2, registro 1010, leiaute 020/2026.
# As 13 respostas S/N devem ser declaradas: "nao" nao e presumido.
CAMPOS_1010 = (
    "IND_EXP", "IND_CCRF", "IND_COMB", "IND_USINA", "IND_VA",
    "IND_EE", "IND_CART", "IND_FORM", "IND_AER", "IND_GIAF1",
    "IND_GIAF3", "IND_GIAF4", "IND_REST_RESSARC_COMPL_ICMS",
)


def _linhas_1010_confirmado(declaracoes: Mapping[str, object] | None) -> list[str]:
    dados = (declaracoes or {}).get("blocos") or {}
    item = dados.get("1") or {}
    if item.get("revisado") is not True:
        return []
    indicadores = item.get("indicadores_1010") or {}
    if not indicadores:
        return []
    if not isinstance(indicadores, Mapping):
        raise ValueError("Registro 1010 exige indicadores S/N documentados")
    if set(indicadores) != set(CAMPOS_1010):
        raise ValueError("Registro 1010 exige os 13 indicadores S/N sem omissoes")
    if any(indicadores[c] not in ("S", "N") for c in CAMPOS_1010):
        raise ValueError("Registro 1010: cada indicador precisa ser S ou N")
    if item.get("situacao") == "SEM_REGISTROS_ADICIONAIS" and any(
        indicadores[c] == "S" for c in CAMPOS_1010
    ):
        raise ValueError("Bloco 1 sem adicionais contradiz indicador 1010=Sim")
    return ["|1001|0|", "|1010|" + "|".join(indicadores[c] for c in CAMPOS_1010) + "|", "|1990|3|"]


_ABERTURAS = {"B": "B001", "G": "G001", "H": "H001", "K": "K001", "1": "1001"}
_FECHAMENTOS = {"B": "B990", "G": "G990", "H": "H990", "K": "K990", "1": "1990"}
_ORDEM = ("0", "B", "C", "D", "E", "G", "H", "K", "1")


def montar_blocos_auxiliares_candidatos(
    *, cnpj: str, competencia: str, uf: str,
    declaracoes: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """Produz somente linhas com ausencia de registros devidamente revisada.

    Um bloco pendente ou que exige detalhamento nunca vira IND_MOV=1.
    """
    analise = analisar_aplicabilidade_blocos(
        cnpj=cnpj, competencia=competencia, uf=uf, declaracoes=declaracoes,
    )
    blocos: dict[str, list[str]] = {}
    for nome in ("B", "G", "H", "K", "1"):
        item = analise["blocos"][nome]
        if nome == "B" and uf != "DF":
            blocos[nome] = ["|B001|1|", "|B990|2|"]
        elif nome in analise["blocos_sem_registros_declarados"]:
            if nome == "1":
                # 1010 e obrigatorio mesmo sem outras informacoes no bloco.
                # Na falta de S/N revisados, manter apenas estrutura de
                # teste com alerta; nunca inferir 13 respostas negativas.
                blocos[nome] = _linhas_1010_confirmado(declaracoes) or [
                    "|1001|1|", "|1990|2|"
                ]
            else:
                blocos[nome] = [
                    f"|{_ABERTURAS[nome]}|1|",
                    f"|{_FECHAMENTOS[nome]}|2|",
                ]
    return {
        "tipo": "BLOCOS_ESTRUTURAIS_CANDIDATOS_NAO_HOMOLOGADOS",
        "cnpj": cnpj, "competencia": competencia, "uf": uf,
        "blocos_candidatos": blocos,
        "blocos_nao_montados": [
            nome for nome in ("B", "G", "H", "K", "1") if nome not in blocos
        ],
        "blocos_pendentes_revisao": analise["blocos_pendentes"],
        "blocos_com_registros_exigidos": analise["blocos_com_registros_a_escriturar"],
        "apto_pva": False,
        "apto_transmitir": False,
    }


def memorizar_estrutura_complementar(
    blocos_fiscais: Mapping[str, Sequence[str]], *,
    cnpj: str, competencia: str, uf: str,
    declaracoes: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """Previa de estrutura completa, nunca EFD fiscal autorizada.

    Exige blocos fiscais 0/C/D/E fornecidos explicitamente. Se houver bloco
    complementar pendente, nao inventa linhas nem totalizador final.
    """
    auxiliares = montar_blocos_auxiliares_candidatos(
        cnpj=cnpj, competencia=competencia, uf=uf, declaracoes=declaracoes,
    )
    if set(blocos_fiscais) != {"0", "C", "D", "E"}:
        raise ValueError(
            "Informe apenas os blocos fiscais 0/C/D/E; blocos auxiliares "
            "exigem revisao pelo motor de aplicabilidade"
        )
    for nome in ("0", "C", "D", "E"):
        linhas = blocos_fiscais.get(nome)
        if not isinstance(linhas, (list, tuple)) or not linhas:
            raise ValueError(f"Bloco fiscal {nome} nao foi informado")
        if any(not isinstance(linha, str) or not linha.startswith("|") for linha in linhas):
            raise ValueError(f"Bloco fiscal {nome} tem linhas invalidas")

    # A composicao estrutural e permissivel apenas quando nao se suprime
    # nenhum bloco pendente e todos os registros informados sao conhecidos.
    if auxiliares["blocos_nao_montados"]:
        return {
            **auxiliares,
            "registros_candidatos": [],
            "diagnostico_estrutura": None,
            "motivo": "Blocos pendentes ou com registros exigidos: nao fechar Bloco 9.",
        }

    todos: list[str] = []
    for nome in _ORDEM:
        if nome in blocos_fiscais:
            todos.extend(blocos_fiscais[nome])
        else:
            todos.extend(auxiliares["blocos_candidatos"][nome])
    try:
        memoria9 = memorizar_bloco_9(todos)
        candidatos = [*todos, *memoria9["candidato_bloco_9"]]
        diagnostico = diagnosticar_estrutura_efd(candidatos)
    except ValueError as exc:
        return {
            **auxiliares,
            "registros_candidatos": [],
            "diagnostico_estrutura": {
                "tipo": "ESTRUTURA_EFD_NAO_HOMOLOGADA",
                "total_achados": 1,
                "achados": [{
                    "codigo": "REGISTRO_ESTRUTURAL_INVALIDO",
                    "bloco": "GERAL",
                    "linha": 0,
                    "detalhe": str(exc),
                }],
                "apto_pva": False,
                "apto_transmitir": False,
            },
            "motivo": "Erro estrutural detectado; memoria candidata bloqueada.",
            "apto_pva": False,
            "apto_transmitir": False,
        }
    return {
        **auxiliares,
        "registros_candidatos": candidatos if not diagnostico["total_achados"] else [],
        "diagnostico_estrutura": diagnostico,
        "motivo": (
            "Estrutura candidata; revisao fiscal integral e PVA pendentes."
            if not diagnostico["total_achados"] else
            "Erro estrutural detectado; memoria candidata bloqueada."
        ),
        "apto_pva": False,
        "apto_transmitir": False,
    }
