"""Triagem assistida de aplicabilidade dos blocos B/G/H/K/1 da EFD.

As decisoes sao por CNPJ, competencia e UF, com referencia documental.
A ausencia de XMLs nao demonstra ausencia de inventario, CIAP, RCPE ou
informacoes do Bloco 1. Nenhuma declaracao libera arquivo para o PVA.
"""
from __future__ import annotations

from collections.abc import Mapping
import re

from src.sped.gerador_xml_cadastro import UFS_BR

# O Bloco B e sempre apresentado na estrutura. Fora do DF, o Guia
# Pratico EFD ICMS/IPI limita-o a B001 sem dados e B990.
SITUACOES_POR_BLOCO: dict[str, tuple[str, str]] = {
    "B": ("ISS_SEM_MOVIMENTO_REVISADO", "ISS_A_ESCRITURAR"),
    "G": ("SEM_CIAP_CONFIRMADO", "CIAP_A_ESCRITURAR"),
    "H": ("SEM_INVENTARIO_EXIGIVEL", "INVENTARIO_A_ESCRITURAR"),
    "K": ("RCPE_NAO_EXIGIVEL", "RCPE_A_ESCRITURAR"),
    "1": ("SEM_REGISTROS_ADICIONAIS", "REGISTROS_ADICIONAIS_A_ESCRITURAR"),
}
ORIENTACOES = {
    "B": "DF: avaliar apuracao do ISS, inclusive B470, conforme regras distritais.",
    "G": "Verificar aquisicoes, saldos e creditos de ativo imobilizado (CIAP).",
    "H": "Verificar inventario exigivel no periodo, inclusive eventos anteriores.",
    "K": "Verificar obrigatoriedade do RCPE e exigencias do estabelecimento/UF.",
    "1": "Verificar 1010, ajustes, ressarcimentos, operacoes especiais e demais informacoes.",
}
BLOCOS = ("B", "G", "H", "K", "1")


def _identidade(cnpj: str, competencia: str, uf: str) -> None:
    if not isinstance(cnpj, str) or not re.fullmatch(r"\d{14}", cnpj):
        raise ValueError("CNPJ do estabelecimento invalido")
    if not isinstance(competencia, str) or not re.fullmatch(r"(0[1-9]|1[0-2])/20\d{2}", competencia):
        raise ValueError("Competencia MM/AAAA invalida")
    if uf not in UFS_BR:
        raise ValueError("UF do estabelecimento invalida")


def analisar_aplicabilidade_blocos(
    *, cnpj: str, competencia: str, uf: str,
    declaracoes: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """Memoria por periodo; nunca conclui que faltam obrigacoes a partir de XMLs."""
    _identidade(cnpj, competencia, uf)
    dados = declaracoes if declaracoes is not None else {}
    if not isinstance(dados, Mapping):
        raise ValueError("Declaracoes de blocos precisam ser objeto")
    if dados:
        if (dados.get("cnpj_empresa"), dados.get("competencia"), dados.get("uf")) != (
            cnpj, competencia, uf
        ):
            raise ValueError("Declaracoes de blocos pertencem a outro CNPJ, competencia ou UF")
        if dados.get("origem") != "DECLARADO_PELO_USUARIO":
            raise ValueError("Origem das declaracoes de blocos nao confirmada")
    informados = dados.get("blocos", {})
    if not isinstance(informados, Mapping):
        raise ValueError("Declaracoes precisam ser por bloco")
    if set(informados) - set(BLOCOS):
        raise ValueError("Bloco desconhecido nas declaracoes")
    if uf != "DF" and "B" in informados:
        raise ValueError("Fora do DF, o Bloco B segue regra estrutural B001/B990")

    estados: dict[str, dict[str, object]] = {}
    pendentes: list[str] = []
    com_registros: list[str] = []
    sem_registros_declarados: list[str] = []
    for bloco in BLOCOS:
        if bloco == "B" and uf != "DF":
            estados[bloco] = {
                "situacao": "SOMENTE_ABERTURA_ENCERRAMENTO",
                "origem": "REGRA_ESTRUTURAL_UF",
                "referencia": "Guia Pratico EFD ICMS/IPI - Bloco B fora do DF",
                "orientacao": "Somente B001 (IND_DAD=1) e B990; nao ha declaracao de ISS.",
                "registros_estrutura_candidatos": ["|B001|1|", "|B990|2|"],
                "exige_detalhamento": False,
            }
            continue

        item = informados.get(bloco)
        if item is None:
            estados[bloco] = {
                "situacao": "PENDENTE",
                "orientacao": ORIENTACOES[bloco],
                "registros_estrutura_candidatos": [],
                "exige_detalhamento": None,
            }
            pendentes.append(bloco)
            continue
        if not isinstance(item, Mapping):
            raise ValueError(f"Bloco {bloco}: declaracao invalida")
        if item.get("revisado") is not True:
            raise ValueError(f"Bloco {bloco}: revisao nao confirmada expressamente")
        situacao = item.get("situacao")
        if situacao not in SITUACOES_POR_BLOCO[bloco]:
            raise ValueError(f"Bloco {bloco}: situacao invalida")
        referencia = item.get("referencia")
        if not isinstance(referencia, str):
            raise ValueError(f"Bloco {bloco}: referencia documental obrigatoria")
        referencia = referencia.strip()
        if not 8 <= len(referencia) <= 200 or any(
            ord(c) < 32 or c in "|<>" for c in referencia
        ):
            raise ValueError(f"Bloco {bloco}: referencia documental invalida")
        if bloco == "1":
            # SP: Portaria CAT 147/2009, art. 3 par. 2 e Anexo I item 17,
            # incluido pela Portaria SRE 44/2023, dispensa 1601 desde 01/2023.
            # Guia Pratico 3.2.2: indicador de registro dispensado pela UF = N.
            # Isso NAO presume as outras 12 respostas do registro 1010.
            # Os indicadores S/N nao podem ser deduzidos da situacao geral.
            # 1010 e exigido mesmo sem demais registros do Bloco 1.
            CAMPOS_1010 = (
    "IND_EXP", "IND_CCRF", "IND_COMB", "IND_USINA", "IND_VA",
    "IND_EE", "IND_CART", "IND_FORM", "IND_AER", "IND_GIAF1",
    "IND_GIAF3", "IND_GIAF4", "IND_REST_RESSARC_COMPL_ICMS",
            )
            indicadores = item.get("indicadores_1010") or {}
            if not isinstance(indicadores, Mapping):
                raise ValueError("Bloco 1: indicadores 1010 invalidos")
            if indicadores and (
                set(indicadores) != set(CAMPOS_1010)
                or any(indicadores[c] not in ("S", "N") for c in CAMPOS_1010)
            ):
                raise ValueError("1010 exige 13 respostas S/N completas")
            if uf == "SP" and int(competencia[-4:]) >= 2023 and indicadores.get("IND_CART") == "S":
                raise ValueError(
                    "SP: registro 1601 dispensado desde 01/2023; "
                    "1010.IND_CART deve ser N (Portaria SRE 44/2023). "
                    "Os outros indicadores exigem revisao."
                )
            if situacao == "SEM_REGISTROS_ADICIONAIS" and any(
                v == "S" for v in indicadores.values()
            ):
                raise ValueError("Bloco 1 sem adicionais conflita com 1010=S")
        exige = situacao == SITUACOES_POR_BLOCO[bloco][1]
        if exige:
            com_registros.append(bloco)
        else:
            sem_registros_declarados.append(bloco)
        estados[bloco] = {
            "situacao": situacao,
            "origem": "DECLARADO_PELO_USUARIO",
            "referencia": referencia,
            "orientacao": ORIENTACOES[bloco],
            "registros_estrutura_candidatos": [],
            "exige_detalhamento": exige,
        }

    # A triagem nao representa homologacao dos registros, tributacao, PVA
    # ou exatidao da referida declaracao.
    return {
        "tipo": "APLICABILIDADE_BLOCOS_PRELIMINAR",
        "cnpj": cnpj, "competencia": competencia, "uf": uf,
        "blocos": estados,
        "blocos_pendentes": pendentes,
        "blocos_com_registros_a_escriturar": com_registros,
        "blocos_sem_registros_declarados": sem_registros_declarados,
        "revisao_completa": not pendentes,
        "apto_pva": False,
        "apto_transmitir": False,
    }



def preparar_revisao_blocos_lote(
    declaracoes: Mapping[str, object],
    alteracoes: Mapping[str, Mapping[str, object]],
    *,
    conferencia_confirmada: bool = False,
) -> dict[str, object]:
    """Prepara revisoes em conjunto sem alterar as declaracoes existentes.

    Cada bloco requer escolha e referencia proprias. Uma referencia comum
    pode ser reutilizada pela interface, mas nunca prova automaticamente
    a inexistencia de obrigacoes. A confirmacao humana e obrigatoria.
    """
    if conferencia_confirmada is not True:
        raise ValueError("Confirme a conferencia documental antes de salvar.")
    if not isinstance(declaracoes, Mapping) or not isinstance(alteracoes, Mapping):
        raise ValueError("Declaracoes e alteracoes devem ser objetos.")
    cnpj = str(declaracoes.get("cnpj_empresa") or "")
    competencia = str(declaracoes.get("competencia") or "")
    uf = str(declaracoes.get("uf") or "")
    analisar_aplicabilidade_blocos(
        cnpj=cnpj, competencia=competencia, uf=uf, declaracoes=declaracoes,
    )
    disponiveis = set(BLOCOS) if uf == "DF" else {"G", "H", "K", "1"}
    if not alteracoes:
        raise ValueError("Selecione ao menos um bloco para revisar.")
    if set(alteracoes) - disponiveis:
        raise ValueError("Bloco nao disponivel para revisao nesta UF.")

    atuais = declaracoes.get("blocos") or {}
    blocos = {nome: dict(item) for nome, item in atuais.items()}
    for bloco, alteracao in alteracoes.items():
        if not isinstance(alteracao, Mapping):
            raise ValueError(f"Bloco {bloco}: revisao invalida.")
        escolha = str(alteracao.get("opcao") or "")
        if escolha == "REMOVER":
            blocos.pop(bloco, None)
            continue
        if escolha not in ("1", "2"):
            raise ValueError(f"Bloco {bloco}: escolha 1, 2 ou REMOVER.")
        referencia = str(alteracao.get("referencia") or "").strip()
        if not (8 <= len(referencia) <= 200) or any(
            ord(c) < 32 or c in "|<>" for c in referencia
        ):
            raise ValueError(
                f"Bloco {bloco}: informe referencia documental valida (8 a 200 caracteres)."
            )
        registro: dict[str, object] = {
            "situacao": SITUACOES_POR_BLOCO[bloco][int(escolha) - 1],
            "revisado": True,
            "referencia": referencia,
        }
        if bloco == "1" and escolha == "1":
            if alteracao.get("confirmacao_1010") is not True:
                raise ValueError(
                    "Bloco 1: confirme expressamente os 13 indicadores N do 1010."
                )
            from src.sped.gerador_xml_blocos_estrutura import CAMPOS_1010
            registro["indicadores_1010"] = {
                campo: "N" for campo in CAMPOS_1010
            }
        blocos[bloco] = registro
    candidato = {**declaracoes, "blocos": blocos}
    analisar_aplicabilidade_blocos(
        cnpj=cnpj, competencia=competencia, uf=uf, declaracoes=candidato,
    )
    return candidato



def preparar_indicadores_1010(
    declaracoes: Mapping[str, object],
    indicadores: Mapping[str, str],
    *,
    referencia: str,
    conferencia_confirmada: bool = False,
    sem_registros_adicionais_confirmado: bool = False,
) -> dict[str, object]:
    """Registra o 1010 e, se confirmado, conclui a ausencia de adicionais.

    Nao inventa registros adicionais nem substitui a conferencia da UF.
    """
    from src.sped.gerador_xml_blocos_estrutura import CAMPOS_1010

    if conferencia_confirmada is not True:
        raise ValueError("Confirme a revisao documental dos 13 indicadores.")
    if not isinstance(indicadores, Mapping) or set(indicadores) != set(CAMPOS_1010):
        raise ValueError("O registro 1010 exige os 13 indicadores, sem omissoes.")
    if any(indicadores[campo] not in ("S", "N") for campo in CAMPOS_1010):
        raise ValueError("Cada indicador 1010 deve ser S ou N.")
    if sem_registros_adicionais_confirmado and any(
        indicadores[campo] != "N" for campo in CAMPOS_1010
    ):
        raise ValueError(
            "Nao e possivel declarar SEM REGISTROS ADICIONAIS: "
            "ha indicador S no 1010. Mantenha A ESCRITURAR e trate o registro."
        )
    if not isinstance(referencia, str) or not 8 <= len(referencia.strip()) <= 200:
        raise ValueError("Informe referencia documental de 8 a 200 caracteres.")
    if any(ord(c) < 32 or c in "|<>" for c in referencia):
        raise ValueError("Referencia documental invalida.")
    cnpj = str(declaracoes.get("cnpj_empresa") or "")
    competencia = str(declaracoes.get("competencia") or "")
    uf = str(declaracoes.get("uf") or "")
    analisar_aplicabilidade_blocos(
        cnpj=cnpj, competencia=competencia, uf=uf, declaracoes=declaracoes,
    )
    atuais = declaracoes.get("blocos") or {}
    anterior = atuais.get("1")
    if not isinstance(anterior, Mapping) or anterior.get("revisado") is not True:
        raise ValueError("Revise primeiro a aplicabilidade do Bloco 1.")
    novo_bloco = {
        **anterior,
        "referencia": referencia.strip(),
        "indicadores_1010": {campo: indicadores[campo] for campo in CAMPOS_1010},
    }
    if sem_registros_adicionais_confirmado:
        # Requer ato explicito do usuario alem dos 13 indicadores N.
        # A ausencia de obrigacoes nao pode ser deduzida de XMLs.
        novo_bloco["situacao"] = "SEM_REGISTROS_ADICIONAIS"
    candidato = {
        **declaracoes,
        "blocos": {**atuais, "1": novo_bloco},
    }
    analisar_aplicabilidade_blocos(
        cnpj=cnpj, competencia=competencia, uf=uf, declaracoes=candidato,
    )
    return candidato


def formatar_painel_aplicabilidade(resultado: Mapping[str, object]) -> str:
    linhas = [
        "APLICABILIDADE B/G/H/K/1 - REVISAO ASSISTIDA / NAO TRANSMITIR",
        f"CNPJ {resultado['cnpj']} | {resultado['competencia']} | {resultado['uf']}",
        "",
    ]
    for bloco, item in resultado["blocos"].items():
        linhas.append(f"BLOCO {bloco}: {item['situacao']}")
        linhas.append(f"  {item['orientacao']}")
        if item.get("referencia"):
            linhas.append(f"  Referencia: {item['referencia']}")
    if resultado["uf"] == "SP" and int(str(resultado["competencia"])[-4:]) >= 2023:
        linhas.extend((
            "",
            "SP: registro 1601 DISPENSADO desde 01/2023 (Portaria CAT 147/2009,",
            "Anexo I, item 17, incluido pela Portaria SRE 44/2023).",
            "1010.IND_CART=N por dispensa; os outros 12 indicadores",
            "precisam ser conferidos. Nao presumir ausencia de outros registros.",
        ))
    linhas.extend((
        "",
        "Blocos sem revisao: " + (", ".join(resultado["blocos_pendentes"]) or "nenhum"),
        "Blocos com registros a escriturar: " +
        (", ".join(resultado["blocos_com_registros_a_escriturar"]) or "nenhum declarado"),
        "Ausencia de XMLs NAO autoriza declarar sem movimento.",
        "Nenhuma declaracao substitui apuracao, registros exigidos ou PVA.",
    ))
    return "\n".join(linhas)
