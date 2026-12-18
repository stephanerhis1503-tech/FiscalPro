"""Reaproveitamento documentado de TIPO_ITEM 0200 de uma competencia anterior.

Reclassifica apenas SKUs identicos (EAN, NCM, CEST e unidade), com CNPJ e UF
identicos e aprovacao explicita. Nao importa ICMS, saldos, ajustes, datas nem
creditos do periodo anterior. Nunca homologa o catalogo automaticamente.
"""
from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.sped.gerador_xml_previa import PreviaSpedXML


CAMPOS_IDENTIDADE = ("COD_BARRA", "COD_NCM", "CEST", "UNID_INV")
ORIGEM = "PREVIA_ANTERIOR_0200_CONFERIDA"


def _mes(competencia: str) -> datetime:
    try:
        data = datetime.strptime(competencia, "%m/%Y")
    except (TypeError, ValueError) as exc:
        raise ValueError("Competencia 0200 deve ser MM/AAAA") from exc
    if data.strftime("%m/%Y") != competencia:
        raise ValueError("Competencia 0200 invalida")
    return data


def propor_reaproveitamento_0200(
    previa: "PreviaSpedXML", anterior: Mapping[str, object],
    *, arquivo_fonte: str,
) -> dict[str, object]:
    """Compara o JSON do periodo anterior; nao modifica a previa."""
    if anterior.get("tipo") != "PREVIA_NAO_TRANSMITIR":
        raise ValueError("Selecione a previa JSON conferida do mes anterior")
    if anterior.get("cnpj") != previa.cnpj or anterior.get("uf") != previa.uf:
        raise ValueError("O 0200 anterior pertence a outro CNPJ ou UF")
    origem = str(anterior.get("competencia") or "")
    if _mes(origem) >= _mes(previa.competencia):
        raise ValueError("A previa-fonte deve ser de competencia anterior")
    produtos = anterior.get("produtos_0200")
    confirmacoes = anterior.get("tipos_item_confirmados")
    if not isinstance(produtos, list) or not isinstance(confirmacoes, Mapping):
        raise ValueError("JSON anterior sem produtos e confirmacoes de revenda")
    if len(produtos) > 50000 or len(confirmacoes) > 50000:
        raise ValueError("JSON anterior possui catalogo acima do limite")
    confirmados: set[str] = set()
    for lista in confirmacoes.values():
        if not isinstance(lista, Mapping):
            raise ValueError("Confirmacoes de TIPO_ITEM anteriores invalidas")
        for codigo, tipo in lista.items():
            if tipo == "00":
                confirmados.add(str(codigo))
    if not confirmados:
        raise ValueError("JSON anterior sem TIPO_ITEM=00 explicitamente confirmado")
    antigos: dict[str, Mapping[str, object]] = {}
    for item in produtos:
        if not isinstance(item, Mapping):
            raise ValueError("Produto 0200 anterior malformado")
        codigo = str(item.get("COD_ITEM") or "")
        if not codigo or codigo in antigos:
            raise ValueError("COD_ITEM anterior vazio ou duplicado")
        antigos[codigo] = item
    atuais: dict[str, Mapping[str, object]] = {}
    for item in previa.produtos_0200:
        codigo = str(item.get("COD_ITEM") or "")
        if not codigo or codigo in atuais:
            raise ValueError("COD_ITEM atual vazio ou duplicado")
        atuais[codigo] = item

    aprovaveis: dict[str, dict[str, str]] = {}
    divergentes: dict[str, str] = {}
    for codigo in sorted(confirmados):
        ant = antigos.get(codigo)
        atual = atuais.get(codigo)
        if ant is None or ant.get("TIPO_ITEM") != "00":
            divergentes[codigo] = "Sem confirmacao 0200 antiga consistente"
            continue
        if atual is None:
            divergentes[codigo] = "SKU nao encontrado no mes atual"
            continue
        if qualquer := [
            campo for campo in CAMPOS_IDENTIDADE
            if not str(ant.get(campo) or "").strip()
            or str(ant.get(campo) or "").strip() != str(atual.get(campo) or "").strip()
        ]:
            divergentes[codigo] = "Divergencia de " + ", ".join(qualquer)
            continue
        if atual.get("TIPO_ITEM") not in ("", "REVISAR", "00", None):
            divergentes[codigo] = "TIPO_ITEM atual conflitante"
            continue
        aprovaveis[codigo] = {
            "TIPO_ITEM": "00",
            **{campo: str(atual[campo]).strip() for campo in CAMPOS_IDENTIDADE},
        }
    if not aprovaveis:
        raise ValueError("Nenhum SKU 0200 identico para reaproveitar; conferir cadastro")
    if not isinstance(arquivo_fonte, str) or not arquivo_fonte.strip():
        raise ValueError("Informe o arquivo fonte da classificacao anterior")
    return {
        "origem": ORIGEM,
        "cnpj_empresa": previa.cnpj,
        "competencia": previa.competencia,
        "competencia_anterior": origem,
        "uf": previa.uf,
        "arquivo_fonte": arquivo_fonte.strip()[:200],
        "confirmado_pelo_usuario": False,
        "itens": aprovaveis,
        "divergencias": divergentes,
    }


def validar_reaproveitamento_0200(
    declaracao: Mapping[str, object] | None,
    *, cnpj: str, competencia: str, uf: str,
) -> dict[str, object]:
    if not declaracao:
        return {}
    if not isinstance(declaracao, Mapping):
        raise ValueError("Reaproveitamento 0200 invalido")
    if (declaracao.get("origem") != ORIGEM
            or declaracao.get("cnpj_empresa") != cnpj
            or declaracao.get("competencia") != competencia
            or declaracao.get("uf") != uf
            or declaracao.get("confirmado_pelo_usuario") is not True):
        raise ValueError("Reaproveitamento 0200 sem identificacao ou confirmacao")
    if _mes(str(declaracao.get("competencia_anterior") or "")) >= _mes(competencia):
        raise ValueError("Reaproveitamento 0200 exige competencia anterior")
    if not str(declaracao.get("arquivo_fonte") or "").strip():
        raise ValueError("Reaproveitamento 0200 sem arquivo de origem")
    itens = declaracao.get("itens")
    if not isinstance(itens, Mapping) or not 0 < len(itens) <= 50000:
        raise ValueError("Reaproveitamento 0200 sem itens documentados")
    validos: dict[str, dict[str, str]] = {}
    for codigo, item in itens.items():
        if not isinstance(codigo, str) or not codigo.strip() or not isinstance(item, Mapping):
            raise ValueError("SKU 0200 reaproveitado invalido")
        if item.get("TIPO_ITEM") != "00" or any(
            not isinstance(item.get(campo), str) or not item.get(campo).strip()
            for campo in CAMPOS_IDENTIDADE
        ):
            raise ValueError(f"SKU {codigo}: classificacao ou identificacao incompleta")
        validos[codigo] = {
            "TIPO_ITEM": "00",
            **{campo: item[campo] for campo in CAMPOS_IDENTIDADE},
        }
    return {
        **declaracao,
        "itens": validos,
    }


def aplicar_reaproveitamento_0200(
    previa: "PreviaSpedXML", declaracao: Mapping[str, object] | None,
) -> dict[str, object]:
    """Aplica so 0200; revalida cada campo contra a previa atual."""
    dados = validar_reaproveitamento_0200(
        declaracao, cnpj=previa.cnpj,
        competencia=previa.competencia, uf=previa.uf,
    )
    if not dados:
        return dict(previa.diagnostico_catalogo)
    produtos = {p["COD_ITEM"]: p for p in previa.produtos_0200}
    if len(produtos) != len(previa.produtos_0200):
        raise ValueError("0200 atual contem COD_ITEM duplicado")
    for codigo, item in dados["itens"].items():
        atual = produtos.get(codigo)
        if atual is None or any(
            str(atual.get(campo) or "").strip() != item[campo]
            for campo in CAMPOS_IDENTIDADE
        ) or atual.get("TIPO_ITEM") not in ("", None, "REVISAR", "00"):
            raise ValueError(
                f"0200 {codigo}: dados alterados desde a revisao anterior; "
                "nao reaproveitar sem nova conferencia"
            )
    for codigo in dados["itens"]:
        produtos[codigo]["TIPO_ITEM"] = "00"
    previa.reaproveitamento_0200 = dict(dados)
    pendentes = sorted(
        p["COD_ITEM"] for p in previa.produtos_0200
        if p.get("TIPO_ITEM") in (None, "", "REVISAR")
    )
    diag = dict(previa.diagnostico_catalogo)
    diag.update({
        "qtd_itens_0200_reaproveitados": len(dados["itens"]),
        "qtd_tipos_pendentes": len(pendentes),
        "codigos_tipo_pendentes": pendentes,
        "catalogo_homologado": False,
        "observacao_reaproveitamento": (
            "TIPO_ITEM reaproveitado por evidencia do periodo anterior, "
            "mesmo CNPJ/UF/SKU/EAN/NCM/CEST/unidade e confirmacao explicita. "
            "Nao valida estoque nem apuracao do mes atual."
        ),
    })
    previa.diagnostico_catalogo = diag
    return diag
