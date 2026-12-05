"""Conferencia estrutural conservadora da previa EFD a partir de XMLs.

Nao substitui escrituracao, apuracao ICMS ou validacao do PVA.
"""
from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation


def _decimal(valor: object) -> Decimal | None:
    if valor is None or isinstance(valor, bool):
        return None
    bruto = str(valor).strip()
    if not bruto or bruto.upper().startswith(("REVISAR", "NAO_CLASSIFICADO")):
        return None
    try:
        numero = Decimal(bruto.replace(",", "."))
    except (InvalidOperation, ValueError):
        return None
    if not numero.is_finite():
        return None
    return numero


def conferir_integridade_documental(preview: Mapping[str, object]) -> dict[str, object]:
    """Detecta inconsistencias comprovaveis sem inventar zeros em campos vazios."""
    if not isinstance(preview, Mapping):
        raise ValueError("Previa precisa ser objeto")
    achados: list[dict[str, str]] = []
    vistos: set[tuple[str, str]] = set()

    def apontar(codigo: str, registro: str, chave: str, detalhe: str) -> None:
        achados.append({
            "codigo": codigo, "registro": registro,
            "chave": chave, "detalhe": detalhe,
        })

    for grupo, registro, mapa in (
        (preview.get("documentos") or [], "C100", "c100"),
        (preview.get("transportes_d100") or [], "D100", "d100"),
    ):
        for item in grupo:
            if not isinstance(item, Mapping):
                apontar("DOCUMENTO_MALFORMADO", registro, "", "Item nao e objeto")
                continue
            dados = item.get(mapa) or {}
            if not isinstance(dados, Mapping):
                apontar("REGISTRO_MALFORMADO", registro, "", "Registro principal ausente")
                continue
            chave = str(dados.get("CHV_NFE" if registro == "C100" else "CHV_CTE") or item.get("chave") or "")
            if chave:
                identidade = (registro, chave)
                if identidade in vistos:
                    apontar("CHAVE_DUPLICADA", registro, chave, "Documento repetido na previa")
                vistos.add(identidade)
            analiticos = item.get("c190" if registro == "C100" else "d190") or []
            if not isinstance(analiticos, list):
                apontar("ANALITICOS_MALFORMADOS", registro, chave, "Analiticos nao sao lista")
                continue
            operacoes = []
            impostos = []
            for grupo_analitico in analiticos:
                if not isinstance(grupo_analitico, Mapping):
                    apontar("ANALITICO_MALFORMADO", "C190" if registro == "C100" else "D190",
                            chave, "Grupo analitico nao e objeto")
                    continue
                operacoes.append(_decimal(grupo_analitico.get("VL_OPR")))
                impostos.append(_decimal(grupo_analitico.get("VL_ICMS")))
            # C190: VL_OPR nao equivale necessariamente a VL_DOC (frete, desconto,
            # ST e outras parcelas). Comparar somente o ICMS proprio declarado.
            if registro == "C100" and impostos and all(v is not None for v in impostos):
                informado = _decimal(dados.get("VL_ICMS"))
                if informado is not None and abs(informado - sum(impostos)) > Decimal("0.01"):
                    apontar("ICMS_C100_C190_DIVERGENTE", "C100/C190", chave,
                            "Soma ICMS dos C190 diverge do C100 em mais de R$ 0,01")
            if registro == "D100" and operacoes and all(v is not None for v in operacoes):
                servico = _decimal(dados.get("VL_SERV"))
                # Em CT-e com outros componentes, VL_SERV pode diferir dos
                # grupos D190: verificar, nunca corrigir automaticamente.
                if servico is not None and abs(servico - sum(operacoes)) > Decimal("0.01"):
                    apontar("SERVICO_D100_D190_DIVERGENTE", "D100/D190", chave,
                            "VL_SERV difere da soma VL_OPR D190 em mais de R$ 0,01")

    codigos: set[str] = set()
    for produto in preview.get("produtos_0200") or []:
        if not isinstance(produto, Mapping):
            apontar("PRODUTO_MALFORMADO", "0200", "", "Produto nao e objeto")
            continue
        codigo = str(produto.get("COD_ITEM") or "").strip()
        if codigo and codigo in codigos:
            apontar("COD_ITEM_DUPLICADO", "0200", "", f"Codigo duplicado: {codigo}")
        codigos.add(codigo)

    return {
        "tipo": "INTEGRIDADE_DOCUMENTAL_PRELIMINAR",
        "achados": achados,
        "quantidade_achados": len(achados),
        "sem_divergencia_estrutural_detectada": len(achados) == 0,
        "apto_pva": False,
        "apto_transmitir": False,
    }
