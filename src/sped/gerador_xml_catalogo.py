"""Confirmacoes assistidas de TIPO_ITEM do registro 0200, sem alterar XML.

O informante deve usar seu codigo interno no 0200. A confirmacao de revenda
nao valida COD_ITEM, NCM, CEST, unidade 0190, estoque ou direito a credito.
Apenas transfere a declaracao do usuario para a previa do estabelecimento
e competencia que possuem o documento de entrada original no lote.
"""
from __future__ import annotations

from typing import Mapping, TYPE_CHECKING
import re

if TYPE_CHECKING:
    from src.sped.gerador_xml_previa import PreviaSpedXML


def codigos_revenda_transferencia(preview: "PreviaSpedXML", chave_nf: str) -> list[str]:
    """Mostra COD_ITEM de NF-e recebida com CFOP 2152, sem os classificar."""
    if not re.fullmatch(r"\d{44}", chave_nf):
        raise ValueError("Chave da NF-e deve conter 44 digitos")
    docs = [d for d in preview.documentos if d.chave == chave_nf]
    if len(docs) != 1:
        raise ValueError("NF-e selecionada nao existe uma unica vez nesta previa")
    doc = docs[0]
    c100 = doc.c100
    origens = [
        d for d in preview.inventario.documentos
        if d.chave == chave_nf and d.modelo == "55" and d.direcao == "ENTRADA"
    ]
    if len(origens) != 1:
        raise ValueError("Nao foi possivel conferir a NF-e de entrada no inventario XML")
    origem = origens[0]
    # Data de entrada ainda nao confirmada pode tornar COD_SIT=REVISAR
    # na previa, embora o cStat do documento original seja 100 ou 150.
    # TIPO_ITEM e independente de DT_E_S. Nao validar como AUTORIZADA
    # quando houver ausencia de protocolo, denegacao ou cancelamento.
    situacoes_documento_autorizado = {
        "AUTORIZADA", "REVISAR_DATA_ENTRADA", "REVISAR_DIA_ENTRADA",
    }
    if c100.get("IND_OPER") != "0" or c100.get("COD_MOD") != "55":
        raise ValueError(
            "A NF-e de transferencia deve ser entrada modelo 55; "
            f"IND_OPER={c100.get('IND_OPER')}, MOD={c100.get('COD_MOD')}."
        )
    if origem.situacao not in situacoes_documento_autorizado:
        raise ValueError(
            "Protocolo ou situacao da NF-e exige revisao antes de classificar itens: "
            f"{origem.situacao}."
        )
    if c100.get("COD_SIT") not in {"00", "REVISAR"}:
        raise ValueError(f"Situacao fiscal da NF-e nao esperada: {c100.get('COD_SIT')}")
    if not doc.c170:
        raise ValueError(
            "A NF-e foi identificada, mas os itens C170 nao foram carregados. "
            "Confira se o ZIP de saídas inclui ENTRADA TRANSFERENCIA.xml "
            "e gere novamente a previa."
        )
    if any(i.get("CFOP") != "2152" for i in doc.c170):
        raise ValueError("A transferencia deve ter somente itens com CFOP de entrada 2152")
    codigos = [str(i.get("COD_ITEM", "")).strip() for i in doc.c170]
    if not all(codigos):
        raise ValueError("Ha COD_ITEM vazio na transferencia; revisar antes de classificar")
    return sorted(set(codigos))



def aplicar_descricoes_unidades_confirmadas(
    preview: "PreviaSpedXML",
    descricoes: Mapping[str, str] | None,
) -> dict[str, object]:
    """Confirma DESCR de 0190 somente para unidades existentes no lote.

    Nao classifica mercadoria nem comprova estoque, catalogo ou codigo interno.
    Nenhum valor e presumido do codigo UNID; requer entrada explicita.
    """
    informadas = descricoes or {}
    if not isinstance(informadas, Mapping):
        raise ValueError("Descricoes do 0190 devem ser mapa UNID -> DESCR")
    unidades = {p.get("UNID"): p for p in preview.unidades_0190}
    atualizacoes: dict[str, str] = {}
    for unidade, descricao in informadas.items():
        if not isinstance(unidade, str) or unidade not in unidades:
            raise ValueError(f"Unidade {unidade!r} nao encontrada no 0190 do lote")
        if not isinstance(descricao, str):
            raise ValueError(f"Descricao da unidade {unidade} deve ser texto")
        valor = descricao.strip()
        if (not valor or len(valor) > 255 or valor.upper() == "REVISAR"
                or any(ord(c) < 32 or ord(c) == 127 for c in valor)):
            raise ValueError(f"Descricao 0190 invalida para a unidade {unidade}")
        anterior = unidades[unidade].get("DESCR", "")
        if anterior not in {"", "REVISAR", valor}:
            raise ValueError(f"Descricao 0190 existente diverge para {unidade}")
        atualizacoes[unidade] = valor
    for unidade, descricao in atualizacoes.items():
        unidades[unidade]["DESCR"] = descricao
    preview.descricoes_unidades_confirmadas = dict(atualizacoes)
    pendentes = [
        p["UNID"] for p in preview.unidades_0190
        if not p.get("DESCR") or p.get("DESCR") == "REVISAR"
    ]
    return {
        "qtd_descricoes_confirmadas": len(atualizacoes),
        "unidades_pendentes": sorted(pendentes),
        "catalogo_homologado": False,
    }




def conferir_catalogo_olist_compartilhado(
    preview: "PreviaSpedXML",
    declaracao: Mapping[str, object] | None,
) -> dict[str, object]:
    """Confronta 0200 com snapshot Olist e declaracao do uso comum matriz/filial.

    Essa evidencia documental se aplica ao CNPJ informado e aos SKUs do lote,
    nao transfere cadastros de outra empresa nem valida ICMS, CEST legal,
    entradas, saldos, creditos ou disponibilidade de estoque.
    """
    base = dict(preview.diagnostico_catalogo)
    if not declaracao:
        return base
    if not isinstance(declaracao, Mapping):
        raise ValueError("Conferencia Olist deve ser um objeto de evidencia")
    if declaracao.get("cnpj_estabelecimento") != preview.cnpj:
        raise ValueError("Cadastro Olist declarado pertence a outro estabelecimento")
    if declaracao.get("origem") != "OLIST_ERP_COMPARTILHADO":
        raise ValueError("Origem do cadastro compartilhado Olist nao reconhecida")
    if declaracao.get("filial_utiliza_mesmos_skus") is not True:
        raise ValueError("Uso de SKUs compartilhados exige declaracao explicita")
    if not str(declaracao.get("arquivo_fonte", "")).strip():
        raise ValueError("Evidencia deve informar o nome do arquivo Olist conferido")
    itens = declaracao.get("itens")
    if not isinstance(itens, Mapping) or not itens:
        raise ValueError("Evidencia Olist precisa de registros por SKU")
    if len(itens) > 50000:
        raise ValueError("Quantidade de itens na evidencia Olist acima do limite")
    produtos = {p["COD_ITEM"]: p for p in preview.produtos_0200}
    if len(produtos) != len(preview.produtos_0200):
        raise ValueError("COD_ITEM duplicado na previa 0200; nao homologar")
    conferidos: list[str] = []
    divergencias: dict[str, list[str]] = {}
    for cod, produto in produtos.items():
        registro = itens.get(cod)
        if not isinstance(registro, Mapping):
            divergencias[cod] = ["SKU nao encontrado na evidencia Olist"]
            continue
        erros = []
        ean = str(registro.get("ean", "")).strip()
        if not ean or ean != str(produto.get("COD_BARRA", "")).strip():
            erros.append("EAN distinto ou ausente")
        ncm = re.sub(r"\D", "", str(registro.get("ncm", "")))
        if not ncm or ncm != str(produto.get("COD_NCM", "")).strip():
            erros.append("NCM distinto ou ausente")
        cest = re.sub(r"\D", "", str(registro.get("cest", "")))
        if not cest or cest != str(produto.get("CEST", "")).strip():
            erros.append("CEST distinto ou ausente")
        if str(registro.get("situacao", "")).strip().upper() != "ATIVO":
            erros.append("Situacao do cadastro Olist nao confirmada como ativa")
        unidade = str(registro.get("unidade", "")).strip().upper()
        if not (unidade == "UN" and produto.get("UNID_INV") == "UNID"
                and any(
                    u.get("UNID") == "UNID" and u.get("DESCR") == "UNIDADE"
                    for u in preview.unidades_0190
                )):
            erros.append("De-para UN (Olist) / UNID (0190) nao confirmado")
        if produto.get("TIPO_ITEM") != "00":
            erros.append("TIPO_ITEM do 0200 ainda sem confirmacao 00")
        if erros:
            divergencias[cod] = erros
        else:
            conferidos.append(cod)
    total = len(produtos)
    aprovado = bool(total and len(conferidos) == total)
    base.update({
        "fonte_catalogo": "OLIST_ERP_COMPARTILHADO",
        "arquivo_fonte_olist": str(declaracao["arquivo_fonte"]),
        "filial_usa_skus_matriz_confirmado": True,
        "qtd_skus_conciliados_olist": len(conferidos),
        "qtd_produtos_nao_conciliados_olist": len(divergencias),
        "codigos_olist_conciliados": sorted(conferidos),
        "divergencias_olist": divergencias,
        "codigo_interno_conciliado": aprovado,
        "catalogo_homologado": False,
        "catalogo_validacao_fiscal_pendente": True,
        "observacao": (
            "Identificacao documental 0190/0200 conciliada com snapshot Olist e "
            "declaracao de cadastro compartilhado; nao valida enquadramento "
            "tributario, credito, estoque ou SPED TXT."
            if aprovado else
            "Cadastro Olist compartilhado declarado, mas existem divergencias "
            "ou produtos sem evidencia; catalogo 0200 ainda nao homologado."
        ),
    })
    return base



def aplicar_tipos_item_confirmados(
    preview: "PreviaSpedXML",
    confirmacoes_por_nf: Mapping[str, Mapping[str, str]] | None,
) -> dict[str, object]:
    """Altera somente a previa 0200 de itens confirmados, com validacao atomica.

    Estrutura: {chave_nf_entrada: {COD_ITEM: "00"}}.
    Nao aceita classificacoes desconhecidas nem documentos fora do lote.
    """
    confirmacoes = confirmacoes_por_nf or {}
    if not isinstance(confirmacoes, Mapping):
        raise ValueError("Confirmacoes 0200 devem ser um mapa por chave NF-e")
    produtos_por_codigo = {
        p.get("COD_ITEM"): p for p in preview.produtos_0200
    }
    aplicar: dict[str, str] = {}
    origem: dict[str, str] = {}
    for chave, codigos in confirmacoes.items():
        permitidos = set(codigos_revenda_transferencia(preview, str(chave)))
        if not isinstance(codigos, Mapping) or not codigos:
            raise ValueError("Confirmacoes da NF-e precisam de codigos de item")
        for cod, tipo in codigos.items():
            if not isinstance(cod, str) or not cod or cod not in permitidos:
                raise ValueError(f"COD_ITEM {cod!r} nao pertence a transferencia indicada")
            if tipo != "00":
                raise ValueError("Esta etapa confirma somente TIPO_ITEM 00 (revenda)")
            if cod not in produtos_por_codigo:
                raise ValueError(f"COD_ITEM {cod} nao foi encontrado no 0200")
            anterior = aplicar.get(cod)
            if anterior is not None and anterior != tipo:
                raise ValueError(f"Classificacao conflitante de COD_ITEM {cod}")
            aplicar[cod] = tipo
            origem[cod] = str(chave)

    # Aplicar somente apos validar integralmente as confirmacoes.
    for cod, tipo in aplicar.items():
        atual = produtos_por_codigo[cod].get("TIPO_ITEM", "REVISAR")
        if atual not in {"REVISAR", "", tipo}:
            raise ValueError(f"TIPO_ITEM anterior de {cod} em conflito com confirmacao")

    for cod, tipo in aplicar.items():
        produtos_por_codigo[cod]["TIPO_ITEM"] = tipo
    preview.tipos_item_confirmados = {
        str(chave): dict(itens) for chave, itens in confirmacoes.items()
    }
    pendentes = [
        p["COD_ITEM"] for p in preview.produtos_0200
        if p.get("TIPO_ITEM") in {"", "REVISAR", None}
    ]
    unidades_pendentes = [
        u["UNID"] for u in preview.unidades_0190
        if not u.get("DESCR") or u.get("DESCR") == "REVISAR"
    ]
    return {
        "qtd_itens_tipo_00_confirmados": len(aplicar),
        "qtd_produtos_0200": len(preview.produtos_0200),
        "qtd_descricoes_0190_confirmadas": len(preview.descricoes_unidades_confirmadas),
        "qtd_tipos_pendentes": len(pendentes),
        "codigos_tipo_pendentes": sorted(pendentes),
        "unidades_0190_descricao_pendente": sorted(unidades_pendentes),
        "origem_confirmada_por_cod_item": origem,
        "codigo_interno_conciliado": False,
        "catalogo_homologado": False,
        "observacao": (
            "TIPO_ITEM declarado no lote; a descricao 0190 fica pendente apenas "
            "quando nao foi confirmada. Validar correspondencia COD_ITEM com "
            "cadastro interno, NCM/CEST e estoque antes da homologacao; nao gera TXT."
        ),
    }
