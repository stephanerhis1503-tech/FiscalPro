"""Importacao E316 de grupos GNRE revisados, sem copiar automaticamente COD_REC.

O documento Excel e modelo de conferencia, nao comprovante de pagamento.
Somente grupos com SIM e codigos preenchidos entram como rascunho E316.
Nao altera E310, C/D/E110, nao marca revisao final e nao transmite.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from copy import deepcopy
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re

from src.sped.gerador_xml_e300_e310_e316 import (
    CODIGOS_E316, preparar_e300_e310_e316,
)

_HEADERS = (
    "UF", "Código GNRE fonte", "Guias", "Total guias (R$)",
    "COD_OR E316", "COD_REC E316", "MES_REF (mmaaaa)",
    "Referência documental conferida", "Aprovar (SIM/NAO)", "Comentário",
)


def _dinheiro(valor: object) -> Decimal:
    if isinstance(valor, bool) or valor is None:
        raise ValueError("Valor do grupo GNRE nao informado")
    try:
        v = Decimal(str(valor).replace(",", ".").strip())
    except (ValueError, InvalidOperation) as exc:
        raise ValueError("Valor do grupo GNRE nao numerico") from exc
    if not v.is_finite() or v < 0 or v != v.quantize(Decimal("0.01")):
        raise ValueError("Valor do grupo GNRE invalido")
    return v


def _grupos(guias: list[Mapping[str, object]]) -> dict[tuple[str, str], dict[str, object]]:
    grupos: dict[tuple[str, str], dict[str, object]] = defaultdict(
        lambda: {"quantidade": 0, "valor": Decimal("0.00"), "guias": []},
    )
    controles: set[str] = set()
    for guia in guias:
        if not isinstance(guia, Mapping):
            raise ValueError("GNRE conciliada malformada")
        uf = str(guia.get("uf") or "")
        codigo = str(guia.get("cod_rec_gnre") or "")
        controle = str(guia.get("controle_gnre") or "")
        chave_nf = str(guia.get("chave_nf") or "")
        if (not re.fullmatch(r"[A-Z]{2}", uf)
                or not re.fullmatch(r"\d{6}", codigo)
                or not re.fullmatch(r"\d{44}", chave_nf)
                or not controle):
            raise ValueError("GNRE nao identificada para E316")
        if controle in controles:
            raise ValueError("GNRE duplicada no lote")
        controles.add(controle)
        grupo = grupos[(uf, codigo)]
        grupo["quantidade"] += 1
        grupo["valor"] += _dinheiro(guia.get("vl_or"))
        grupo["guias"].append(guia)
    if not grupos:
        raise ValueError("Nenhuma GNRE conciliada disponivel")
    return dict(grupos)


def preparar_importacao_e316_gnre_revisada(
    arquivo: str | Path, *, conciliacao: Mapping[str, object],
    declaracoes_atuais: Mapping[str, object],
) -> tuple[dict[str, object], dict[str, object]]:
    """Monta proposta atomica de E316 para grupos revisados no Excel.

    Reconciliacao de NF-e x GNRE nao substitui a aprovacao do COD_OR,
    COD_REC, MES_REF e suporte das guias por UF. Guia nao prova pagamento.
    """
    if conciliacao.get("tipo") != "PRE_CONCILIACAO_GNRE_NAO_TRANSMITIR":
        raise ValueError("Primeiro importe a conciliacao GNRE no FiscalPro")
    cnpj = str(conciliacao.get("cnpj_empresa") or "")
    competencia = str(conciliacao.get("competencia") or "")
    if (declaracoes_atuais.get("cnpj_empresa") != cnpj
            or declaracoes_atuais.get("competencia") != competencia
            or declaracoes_atuais.get("origem") != "DECLARADO_PELO_USUARIO"):
        raise ValueError("E316: declaracoes de outro CNPJ ou competencia")
    if not re.fullmatch(r"(0[1-9]|1[0-2])/\d{4}", competencia):
        raise ValueError("E316: competencia invalida")
    origem = str(declaracoes_atuais.get("uf_origem") or "")
    grupos = _grupos(conciliacao.get("guias_conciliadas") or [])
    path = Path(arquivo)
    if path.suffix.lower() != ".xlsx" or not path.is_file() or path.stat().st_size > 15 * 1024 * 1024:
        raise ValueError("Selecione a planilha E316 revisada, XLSX ate 15 MB")
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise ValueError("Importacao E316 requer openpyxl") from exc
    pasta = load_workbook(path, read_only=True, data_only=True, keep_links=False)
    try:
        if "Codigos por UF" not in pasta.sheetnames:
            raise ValueError("Planilha nao contem a aba 'Codigos por UF'")
        aba = pasta["Codigos por UF"]
        aba.reset_dimensions()
        linhas: dict[tuple[str, str], tuple[object, ...]] = {}
        achou_cabecalho = False
        for linha_num, linha in enumerate(aba.iter_rows(values_only=True), start=1):
            if linha_num > 500:
                raise ValueError("Modelo E316 com linhas em excesso")
            colunas = tuple(linha)
            if not achou_cabecalho:
                if colunas and str(colunas[0] or "") == "UF":
                    if tuple(str(v or "").strip() for v in colunas[:10]) != _HEADERS:
                        raise ValueError("Cabecalho do modelo E316 alterado")
                    achou_cabecalho = True
                continue
            if not colunas or not colunas[0]:
                continue
            if len(colunas) < 9:
                raise ValueError(f"E316 linha {linha_num}: faltam colunas")
            uf = str(colunas[0]).strip().upper()
            codigo = str(colunas[1]).strip()
            chave = (uf, codigo)
            if chave not in grupos:
                raise ValueError(f"E316 linha {linha_num}: UF/codigo GNRE desconhecido")
            if chave in linhas:
                raise ValueError(f"E316 linha {linha_num}: grupo duplicado")
            g = grupos[chave]
            if (str(colunas[2]).strip() != str(g["quantidade"])
                    or _dinheiro(colunas[3]) != g["valor"]):
                raise ValueError(f"E316 linha {linha_num}: quantidade/valor do grupo alterados")
            linhas[chave] = colunas
        if not achou_cabecalho or set(linhas) != set(grupos):
            raise ValueError("Modelo E316 nao contem todos os grupos conciliados")
    finally:
        pasta.close()

    proposta = deepcopy(dict(declaracoes_atuais))
    ufs = proposta.get("ufs")
    if not isinstance(ufs, dict):
        raise ValueError("E316: mapa de UFs invalido")
    aprovadas = []
    for chave, linha in sorted(linhas.items()):
        uf, codigo_gnre = chave
        aprovacao = str(linha[8] or "").strip().upper()
        if aprovacao not in ("SIM", "NAO"):
            raise ValueError(f"{uf}: a coluna Aprovar deve conter SIM ou NAO")
        if aprovacao == "NAO":
            continue
        cod_or = str(linha[4] or "").strip()
        cod_rec = str(linha[5] or "").strip()
        mes_ref = str(linha[6] or "").strip()
        ref = str(linha[7] or "").strip()
        if cod_or not in CODIGOS_E316:
            raise ValueError(f"{uf}: COD_OR nao validado para E316")
        if not re.fullmatch(r"[A-Za-z0-9./-]+", cod_rec):
            raise ValueError(f"{uf}: COD_REC ainda nao validado")
        if not re.fullmatch(r"(0[1-9]|1[0-2])\d{4}", mes_ref):
            raise ValueError(f"{uf}: MES_REF deve ser mmaaaa")
        if (int(mes_ref[2:]), int(mes_ref[:2])) > (
                int(competencia[3:]), int(competencia[:2])):
            raise ValueError(f"{uf}: MES_REF posterior ao periodo")
        if len(ref) < 8 or len(ref) > 125 or any(x in ref for x in "|\n\r"):
            raise ValueError(f"{uf}: referencia documental nao conferida")
        atual = ufs.get(uf)
        if not isinstance(atual, dict):
            raise ValueError(f"{uf}: UF ausente da declaracao DIFAL")
        # Verificar apenas os registros ja existentes ANTES da importacao.
        # A mesma UF pode ter dois grupos, p.ex. DIFAL e FCP em AL.
        if atual.get("e316"):
            raise ValueError(
                f"{uf}: ja existem E316 na sessao; revisar antes de repetir o lote"
            )
        aprovadas.append((uf, codigo_gnre, cod_or, cod_rec, mes_ref, ref))

    if not aprovadas:
        raise ValueError("Nenhum grupo revisado com SIM; nao houve importacao")
    resumo: dict[str, object] = {
        "qtd_guias": 0, "total": Decimal("0.00"),
        "ufs": set(), "qtd_grupos": len(aprovadas),
        "pagamento_comprovado": False,
    }
    for uf, codigo_gnre, cod_or, cod_rec, mes_ref, ref in aprovadas:
        guias = grupos[(uf, codigo_gnre)]["guias"]
        # Se a mesma UF tem DIFAL e FCP, acumular os dois grupos.
        atual = proposta["ufs"][uf]
        itens = []
        for guia in guias:
            controle = str(guia["controle_gnre"])
            chave_nf = str(guia["chave_nf"])
            ref_item = f"{ref} - controle GNRE {controle}"
            if len(ref_item) > 200:
                raise ValueError(f"{uf}: referencia excede 200 caracteres")
            itens.append({
                "COD_OR": cod_or,
                "VL_OR": str(guia["vl_or"]),
                "DT_VCTO": str(guia["dt_vcto"]),
                "COD_REC": cod_rec,
                "NUM_PROC": "", "IND_PROC": "", "PROC": "",
                "TXT_COMPL": f"GNRE {controle} NF-e {int(chave_nf[25:34])}",
                "MES_REF": mes_ref,
                "referencia_documental": ref_item,
                "documentacao_validada": True,
            })
            resumo["qtd_guias"] += 1
            resumo["total"] += _dinheiro(guia["vl_or"])
        atual["e316"].extend(itens)
        # Preservar E310, mas nao promover apuracao a definitiva.
        atual["revisado"] = False
        resumo["ufs"].add(uf)
    # Validacao preexistente da estrutura E316; nao homologar E310.
    preparar_e300_e310_e316(
        cnpj=cnpj, competencia=competencia, uf_origem=origem,
        declaracoes=proposta,
    )
    resumo["total"] = f"{resumo['total']:.2f}"
    resumo["ufs"] = sorted(resumo["ufs"])
    return proposta, resumo
