"""Revisao E310 simplificada em lote, sob confirmacao documental por UF.

Apenas para UF com DIFAL/FCP XML = E316 documentado, e SEM outros
movimentos/ajustes/saldos, tudo comprovado pelo responsavel na planilha.
Nao altera GNRE, E316, XML, ICMS proprio ou credito de CT-e. Nao transmite.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re

from src.sped.gerador_xml_difal import resumir_difal_nfe
from src.sped.gerador_xml_e300_e310_e316 import (
    CAMPOS_E310, preparar_e300_e310_e316,
)


def _valor(valor: object, *, campo: str) -> Decimal:
    if isinstance(valor, bool) or valor is None or str(valor).strip() == "":
        raise ValueError(f"{campo}: valor nao informado")
    try:
        numero = Decimal(str(valor).strip().replace(",", "."))
    except (ValueError, InvalidOperation) as exc:
        raise ValueError(f"{campo}: numero invalido") from exc
    if not numero.is_finite() or numero < 0 or numero != numero.quantize(Decimal("0.01")):
        raise ValueError(f"{campo}: valor negativo ou com mais de duas casas")
    return numero


def _dados_origem(
    triagens: Sequence[Mapping[str, object]],
    declaracoes: Mapping[str, object],
) -> dict[str, tuple[Decimal, Decimal, Decimal]]:
    """Somas por UF; nao homologar imposto de XML como valor fiscal."""
    resumo = resumir_difal_nfe(triagens)
    ufs = declaracoes.get("ufs")
    if not isinstance(ufs, Mapping):
        raise ValueError("E310: declaracoes de UFs invalidas")
    por_uf: dict[str, tuple[Decimal, Decimal, Decimal]] = {}
    for uf in sorted(set(resumo["por_uf"]) | set(ufs)):
        dados = resumo["por_uf"].get(uf) or {}
        difal = _valor(dados.get("difal_xml_informado", "0.00"), campo=f"{uf}.XML.DIFAL")
        fcp = _valor(dados.get("fcp_xml_informado", "0.00"), campo=f"{uf}.XML.FCP")
        uf_atual = ufs.get(uf) or {}
        if not isinstance(uf_atual, Mapping):
            raise ValueError(f"{uf}: declaracao DIFAL invalida")
        guias = uf_atual.get("e316") or []
        if not isinstance(guias, list):
            raise ValueError(f"{uf}: E316 precisa ser lista")
        total_e316 = Decimal("0.00")
        for i, guia in enumerate(guias, start=1):
            if not isinstance(guia, Mapping) or guia.get("documentacao_validada") is not True:
                raise ValueError(f"{uf}: E316 {i} sem comprovacao documental")
            total_e316 += _valor(guia.get("VL_OR"), campo=f"{uf}.E316.{i}")
        por_uf[uf] = difal, fcp, total_e316
    return por_uf


def preparar_e310_simplificado_lote(
    arquivo: str | Path, *, cnpj: str, competencia: str, uf_origem: str,
    triagens: Sequence[Mapping[str, object]],
    declaracoes_atuais: Mapping[str, object],
) -> tuple[dict[str, object], dict[str, object]]:
    """Aprova somente linhas SIM que passaram por cinco travas documentais.

    Cada zero corresponde a uma declaracao expressa de ausencia do
    movimento (incluindo saldos, ajustes e outros debitos) pelo responsavel,
    nao a inferencia a partir do XML ou das GNRE.
    """
    if not re.fullmatch(r"\d{14}", cnpj) or not re.fullmatch(r"(0[1-9]|1[0-2])/\d{4}", competencia):
        raise ValueError("E310: CNPJ/competencia invalido")
    identidade = (
        declaracoes_atuais.get("cnpj_empresa"), declaracoes_atuais.get("competencia"),
        declaracoes_atuais.get("uf_origem"), declaracoes_atuais.get("origem"),
    )
    if identidade != (cnpj, competencia, uf_origem, "DECLARADO_PELO_USUARIO"):
        raise ValueError("E310: planilha e sessao de estabelecimentos diferentes")
    path = Path(arquivo)
    if path.suffix.lower() != ".xlsx" or not path.is_file() or path.stat().st_size > 15 * 1024 * 1024:
        raise ValueError("Selecione planilha E310 Revisao em XLSX (ate 15 MB)")
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise ValueError("Importacao E310 requer openpyxl") from exc

    origens = _dados_origem(triagens, declaracoes_atuais)
    proposta = deepcopy(dict(declaracoes_atuais))
    ufs = proposta["ufs"]
    aprovadas: list[str] = []
    total_recolher = Decimal("0.00")
    pasta = load_workbook(path, read_only=True, data_only=True, keep_links=False)
    try:
        if "E310 Revisao" not in pasta.sheetnames:
            raise ValueError("A planilha nao possui a aba 'E310 Revisao'")
        aba = pasta["E310 Revisao"]
        aba.reset_dimensions()
        cabecalho_encontrado = False
        conferidas: set[str] = set()
        for numero_linha, linha in enumerate(aba.iter_rows(values_only=True), start=1):
            if numero_linha > 500:
                raise ValueError("Planilha E310 com excesso de linhas")
            celulas = tuple(linha)
            if not cabecalho_encontrado:
                if celulas and str(celulas[0] or "").strip() == "UF":
                    if len(celulas) < 12 or str(celulas[11] or "").strip() != "Aprovar E310 (SIM/NAO)":
                        raise ValueError("Cabecalho da planilha E310 alterado")
                    cabecalho_encontrado = True
                continue
            if not celulas or not celulas[0]:
                continue
            if len(celulas) < 12:
                raise ValueError(f"E310 linha {numero_linha}: campos insuficientes")
            uf = str(celulas[0] or "").strip().upper()
            if uf not in origens or uf not in ufs or uf == uf_origem:
                raise ValueError(f"E310 linha {numero_linha}: UF invalida ou inexistente")
            if uf in conferidas:
                raise ValueError(f"E310 linha {numero_linha}: UF duplicada")
            conferidas.add(uf)
            difal, fcp, total_e316 = origens[uf]
            for indice, esperado in ((1, difal), (2, fcp), (3, total_e316)):
                informado = _valor(celulas[indice], campo=f"E310 linha {numero_linha}")
                if informado != esperado:
                    raise ValueError(
                        f"E310 linha {numero_linha}: referencias XML/E316 alteradas; "
                        "gere novo modelo com dados atuais"
                    )
            aprovacao = str(celulas[11] or "").strip().upper()
            if aprovacao not in ("SIM", "NAO"):
                raise ValueError(f"E310 linha {numero_linha}: Aprovar deve ser SIM ou NAO")
            if aprovacao == "NAO":
                continue
            if difal + fcp != total_e316:
                raise ValueError(
                    f"{uf}: existe diferenca entre XMLs e E316; "
                    "revisar guias, devolucoes e obrigacoes antes do E310 simples"
                )
            controles = [str(celulas[i] or "").strip().upper() for i in (6, 7, 8, 9)]
            if controles != ["SIM"] * 4:
                raise ValueError(
                    f"{uf}: todos os quatro controles documentais G:J precisam ser SIM"
                )
            referencia = str(celulas[10] or "").strip()
            if (len(referencia) < 8 or len(referencia) > 200
                    or any(char in referencia for char in "|\r\n")):
                raise ValueError(f"{uf}: informar referencia documental valida (8 a 200 caracteres)")
            atual = ufs[uf]
            if not isinstance(atual, dict) or atual.get("revisado") is True:
                raise ValueError(f"{uf}: E310 ja revisado ou memoria invalida")
            campos = atual.get("e310") or {}
            if not isinstance(campos, Mapping) or any(str(v).strip() for v in campos.values()):
                raise ValueError(
                    f"{uf}: E310 ja possui campos preenchidos; nao sobrescrever"
                )
            if not atual.get("e316"):
                raise ValueError(f"{uf}: nenhum E316 previamente documentado")
            # Todos os outros campos sao ZERO declarados com evidencia
            # especifica e expressa de nao ocorrencia na planilha.
            e310 = {"IND_MOV_FCP_DIFAL": "1"}
            e310.update({campo: "0.00" for campo in CAMPOS_E310})
            for nome in ("VL_TOT_DEBITOS_DIFAL", "VL_SLD_DEV_ANT_DIFAL", "VL_RECOL_DIFAL"):
                e310[nome] = f"{difal:.2f}"
            for nome in ("VL_TOT_DEB_FCP", "VL_SLD_DEV_ANT_FCP", "VL_RECOL_FCP"):
                e310[nome] = f"{fcp:.2f}"
            atual.update({
                "e310": e310, "revisado": True,
                "referencia_documental": referencia,
                "documentos_conciliados": True,
                "codigos_receita_conferidos": True,
            })
            aprovadas.append(uf)
            total_recolher += difal + fcp
        if not cabecalho_encontrado:
            raise ValueError("Cabecalho E310 Revisao nao encontrado")
        if set(conferidas) != set(origens):
            raise ValueError(
                "Planilha E310 nao contempla todas as UFs da previa; "
                "revisar dados de dezembro"
            )
    finally:
        pasta.close()
    if not aprovadas:
        raise ValueError("Nenhuma UF foi aprovada com SIM; nenhum E310 foi importado")
    auditoria = preparar_e300_e310_e316(
        cnpj=cnpj, competencia=competencia, uf_origem=uf_origem,
        declaracoes=proposta, triagens=list(triagens),
    )
    pendencias_uf = set(auditoria["ufs_sem_candidato"])
    nao_aprovadas = set(aprovadas) & pendencias_uf
    if nao_aprovadas:
        raise ValueError(
            "E310 em lote bloqueado pela auditoria por UF: " + ", ".join(sorted(nao_aprovadas))
        )
    return proposta, {
        "ufs_aprovadas": sorted(aprovadas),
        "quantidade_ufs_aprovadas": len(aprovadas),
        "total_recolher_e310": f"{total_recolher:.2f}",
        "ufs_ainda_pendentes": sorted(pendencias_uf),
        "pagamento_comprovado": False,
        "apto_transmitir": False,
    }
