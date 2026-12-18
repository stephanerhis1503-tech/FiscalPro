"""Validador estrutural EFD-ICMS/IPI independente do PVA.

Valida registros, ordem, aberturas, encerramentos e 9900/9990/9999.
Nao conclui que um bloco sem XML nao teve movimento e nunca aprova a EFD
fiscalmente. Referencia: Guia Pratico EFD-ICMS/IPI, blocos 0 a 9.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
import re

from src.sped.gerador_xml_bloco9_memoria import memorizar_bloco_9

ORDEM_BLOCOS = ("0", "B", "C", "D", "E", "G", "H", "K", "1", "9")
_ABERTURA = {
    "0": "0001", "B": "B001", "C": "C001", "D": "D001",
    "E": "E001", "G": "G001", "H": "H001", "K": "K001",
    "1": "1001", "9": "9001",
}
_ENCERRAMENTO = {
    "0": "0990", "B": "B990", "C": "C990", "D": "D990",
    "E": "E990", "G": "G990", "H": "H990", "K": "K990",
    "1": "1990", "9": "9990",
}
_CODIGO = re.compile(r"[A-Z0-9]{4}")


def diagnosticar_estrutura_efd(registros: Sequence[str]) -> dict[str, object]:
    """Recebe apenas linhas SPED (sem comentarios de auditoria)."""
    if isinstance(registros, (str, bytes)):
        raise ValueError("Forneca uma sequencia de linhas, nao texto bruto")
    if not registros:
        raise ValueError("Nenhum registro para conferir")
    por_bloco: dict[str, list[tuple[int, str, list[str]]]] = {
        bloco: [] for bloco in ORDEM_BLOCOS
    }
    tipos: Counter[str] = Counter()
    achados: list[dict[str, object]] = []

    def apontar(codigo: str, bloco: str, detalhe: str, linha: int = 0) -> None:
        achados.append({
            "codigo": codigo, "bloco": bloco, "linha": linha, "detalhe": detalhe,
        })

    ordem_anterior = -1
    for numero, linha in enumerate(registros, 1):
        if not isinstance(linha, str) or not linha.startswith("|") or not linha.endswith("|"):
            raise ValueError(f"Linha {numero}: formato invalido; exclua comentarios do TXT")
        partes = linha[1:-1].split("|")
        if len(partes) < 2 or not _CODIGO.fullmatch(partes[0]):
            raise ValueError(f"Linha {numero}: REG invalido")
        reg = partes[0]
        bloco = reg[0]
        if bloco not in por_bloco:
            apontar("BLOCO_DESCONHECIDO", bloco, f"Registro {reg} nao reconhecido", numero)
            continue
        tipos[reg] += 1
        por_bloco[bloco].append((numero, reg, partes[1:]))
        ordem = ORDEM_BLOCOS.index(bloco)
        if ordem < ordem_anterior:
            apontar("ORDEM_BLOCOS_INVALIDA", bloco, f"{reg} fora da ordem dos blocos", numero)
        ordem_anterior = max(ordem, ordem_anterior)

    if not registros[0].startswith("|0000|"):
        apontar("SEM_0000_INICIAL", "0", "Registro 0000 precisa ser a primeira linha", 1)
    if not registros[-1].startswith("|9999|"):
        apontar("SEM_9999_FINAL", "9", "Registro 9999 precisa ser a ultima linha", len(registros))
    if tipos.get("0000", 0) != 1:
        apontar("QUANTIDADE_0000_INVALIDA", "0", "Deve haver exatamente um registro 0000")
    if tipos.get("9999", 0) > 1:
        apontar("9999_DUPLICADO", "9", "Encerramento do arquivo repetido")

    ausentes: list[str] = []
    for bloco in ORDEM_BLOCOS:
        linhas = por_bloco[bloco]
        abertura, encerramento = _ABERTURA[bloco], _ENCERRAMENTO[bloco]
        if not linhas:
            ausentes.append(bloco)
            apontar("BLOCO_AUSENTE", bloco, "Abertura e encerramento nao presentes")
            continue
        if tipos[abertura] != 1:
            apontar("ABERTURA_INVALIDA", bloco, f"Esperado um unico {abertura}")
        if tipos[encerramento] != 1:
            apontar("ENCERRAMENTO_INVALIDO", bloco, f"Esperado um unico {encerramento}")
        esperado_inicio = "0000" if bloco == "0" else abertura
        esperado_fim = "9999" if bloco == "9" else encerramento
        if linhas[0][1] != esperado_inicio:
            apontar("ABERTURA_FORA_POSICAO", bloco, f"Bloco deve iniciar por {esperado_inicio}", linhas[0][0])
        if linhas[-1][1] != esperado_fim:
            apontar("ENCERRAMENTO_FORA_POSICAO", bloco, f"Bloco deve terminar por {esperado_fim}", linhas[-1][0])
        if bloco == "0" and (len(linhas) < 2 or linhas[1][1] != "0001"):
            apontar("0001_FORA_POSICAO", bloco, "0001 deve seguir 0000 no inicio do bloco")
        if bloco != "9" and tipos[encerramento] == 1:
            for numero, reg, campos in linhas:
                if reg == encerramento:
                    if len(campos) != 1 or not campos[0].isdigit() or int(campos[0]) != len(linhas):
                        apontar("TOTALIZADOR_BLOCO_DIVERGENTE", bloco,
                                f"{encerramento} deve informar {len(linhas)} linhas", numero)
        if bloco not in ("0", "9") and tipos[abertura] == 1:
            for numero, reg, campos in linhas:
                if reg == abertura:
                    movimento = "0" if len(linhas) > 2 else "1"
                    if campos != [movimento]:
                        apontar("IND_MOV_DIVERGENTE", bloco,
                                f"{abertura} deve indicar {movimento} para os registros apresentados", numero)

    if por_bloco["9"]:
        # Comparar com o Bloco 9 calculado dos registros anteriores:
        # inclusive 9900 do proprio 9900 e a ultima linha 9999.
        anteriores = [linha for linha in registros if linha.startswith("|")
                      and not linha[1:2] == "9"]
        try:
            esperado = memorizar_bloco_9(anteriores)["candidato_bloco_9"]
        except ValueError as exc:
            apontar("MEMORIA_9_INVALIDA", "9", str(exc))
        else:
            atual = [registros[numero - 1] for numero, _, _ in por_bloco["9"]]
            if atual != esperado:
                apontar("BLOCO_9_DIVERGENTE", "9",
                        "Contagens 9900, 9990 ou 9999 nao conferem com as linhas existentes")

    return {
        "tipo": "ESTRUTURA_EFD_NAO_HOMOLOGADA",
        "total_linhas_informadas": len(registros),
        "blocos_ausentes": ausentes,
        "total_achados": len(achados),
        "achados": achados,
        "estrutura_sem_divergencias_detectadas": len(achados) == 0,
        "apto_pva": False,
        "apto_transmitir": False,
    }
