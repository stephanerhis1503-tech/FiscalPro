"""Cancelamento de CT-e comprovado em consulta, aplicado somente na copia fiscal.

A declaracao registra a evidencia conferida pelo usuario; nao simula um evento
XML nem uma consulta on-line a SEFAZ. Cancelamentos de NF-e e classificacoes de
credito nao autorizam esta operacao. Escopo: CT-e regular cancelado no mesmo
periodo da emissao, D100 com COD_SIT 02 e sem filhos, conforme a excecao 1 do
registro D100 do Guia Pratico EFD ICMS/IPI. XML e apuracao E110 sao preservados.
"""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import asdict, is_dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re


_CONTEXTO = (
    "COD_MOD", "NUM_DOC", "SER", "SUB", "CHV_CTE", "IND_OPER", "IND_EMIT",
    "DT_DOC",
)
_D100_CANCELADO = (
    "REG", "IND_OPER", "IND_EMIT", "COD_MOD", "COD_SIT", "SER", "SUB",
    "NUM_DOC", "CHV_CTE",
)
_CAMPOS_ITEM = frozenset((
    "chave", "data_cancelamento", "referencia", "protocolo_cancelamento",
    "documentacao_validada", "contexto",
))
_CAMPOS_IMPORTACAO = frozenset((
    "tipo", "cnpj_empresa", "competencia", "origem", "chave",
    "data_cancelamento", "referencia", "protocolo_cancelamento",
    "documentacao_validada",
))


def _objeto(valor: object) -> Mapping[str, object]:
    if isinstance(valor, Mapping):
        return valor
    if is_dataclass(valor):
        return asdict(valor)
    raise ValueError("Previa ou documento CT-e invalido")


def _identidade(preview: object) -> tuple[str, str]:
    dados = _objeto(preview)
    cnpj = str(dados.get("cnpj") or "")
    competencia = str(dados.get("competencia") or "")
    _validar_identidade(cnpj, competencia)
    return cnpj, competencia


def _validar_identidade(cnpj: str, competencia: str) -> None:
    if not re.fullmatch(r"[0-9]{14}", cnpj) or not re.fullmatch(
        r"(0[1-9]|1[0-2])/20[0-9]{2}", competencia,
    ):
        raise ValueError("Identificacao do cancelamento CT-e invalida")


def _chave(valor: object) -> str:
    if (not isinstance(valor, str)
            or not re.fullmatch(r"[0-9]{44}", valor)
            or valor[20:22] != "57"):
        raise ValueError("Cancelamento exige chave de CT-e modelo 57 com 44 digitos")
    return valor


def _texto(valor: object) -> str:
    if not isinstance(valor, str):
        raise ValueError("Referencia do cancelamento deve ser texto")
    texto = valor.strip()
    if not 8 <= len(texto) <= 400 or any(ord(c) < 32 or c == "|" for c in texto):
        raise ValueError("Referencia do cancelamento exige 8 a 400 caracteres sem separadores")
    return texto


def _protocolo(valor: object) -> str:
    # A imagem/consulta referenciada pode comprovar o evento sem transcricao
    # de um numero pequeno ou ilegivel. Nunca criar um protocolo substituto.
    if valor is None:
        return ""
    if not isinstance(valor, str):
        raise ValueError("Protocolo do cancelamento deve ser texto")
    protocolo = valor.strip()
    if protocolo and not re.fullmatch(r"[0-9]{15,17}", protocolo):
        raise ValueError("Protocolo do cancelamento invalido")
    return protocolo


def _data_cancelamento(valor: object) -> tuple[str, datetime]:
    if not isinstance(valor, str):
        raise ValueError("Data do cancelamento invalida")
    texto = valor.strip()
    if re.fullmatch(r"[0-9]{2}/[0-9]{2}/[0-9]{4}", texto):
        formato = "%d/%m/%Y"
    elif re.fullmatch(r"[0-9]{2}/[0-9]{2}/[0-9]{4} [0-9]{2}:[0-9]{2}:[0-9]{2}", texto):
        formato = "%d/%m/%Y %H:%M:%S"
    else:
        raise ValueError("Data do cancelamento: use DD/MM/AAAA, com horario HH:MM:SS se documentado")
    try:
        data = datetime.strptime(texto, formato)
    except ValueError as exc:
        raise ValueError("Data do cancelamento invalida") from exc
    return data.strftime(formato), data


def _data_documento(valor: object) -> datetime:
    if not isinstance(valor, str):
        raise ValueError("Data de emissao do CT-e invalida")
    formato = "%d%m%Y" if re.fullmatch(r"[0-9]{8}", valor) else "%d/%m/%Y"
    try:
        data = datetime.strptime(valor, formato)
    except ValueError as exc:
        raise ValueError("Data de emissao do CT-e invalida") from exc
    if data.strftime(formato) != valor:
        raise ValueError("Data de emissao do CT-e invalida")
    return data


def _contexto(d100: Mapping[str, object]) -> dict[str, str]:
    return {campo: str(d100.get(campo) or "") for campo in _CONTEXTO}


def _validar_contexto(contexto: object, chave: str, competencia: str,
                      data_cancelamento: datetime) -> dict[str, str]:
    if (not isinstance(contexto, Mapping) or set(contexto) != set(_CONTEXTO)
            or any(not isinstance(v, str) for v in contexto.values())):
        raise ValueError("Ancora documental do cancelamento CT-e ausente ou invalida")
    if (contexto["COD_MOD"] != "57" or contexto["CHV_CTE"] != chave
            or contexto["IND_OPER"] not in {"0", "1"}
            or contexto["IND_EMIT"] not in {"0", "1"}
            or (contexto["IND_EMIT"] == "1" and contexto["IND_OPER"] != "0")):
        raise ValueError("Identidade D100 divergente no cancelamento CT-e")
    numero, serie = contexto["NUM_DOC"], contexto["SER"]
    if (not re.fullmatch(r"[0-9]{1,9}", numero)
            or not re.fullmatch(r"[0-9]{1,3}", serie)
            or numero.zfill(9) != chave[25:34]
            or serie.zfill(3) != chave[22:25]):
        raise ValueError("Numero ou serie do CT-e diverge da chave cancelada")
    emissao = _data_documento(contexto["DT_DOC"])
    if emissao.strftime("%y%m") != chave[2:6]:
        raise ValueError("Data de emissao diverge da chave do CT-e")
    if (emissao.strftime("%m/%Y") != competencia
            or data_cancelamento.strftime("%m/%Y") != competencia):
        raise ValueError("Cancelamento CT-e fora do periodo da emissao exige revisao especifica")
    if data_cancelamento.date() < emissao.date():
        raise ValueError("Cancelamento CT-e anterior a emissao")
    return dict(contexto)


def _alvo(preview: Mapping[str, object], chave: str) -> Mapping[str, object]:
    transportes = preview.get("transportes_d100") or []
    if not isinstance(transportes, list):
        raise ValueError("Lista de CT-e invalida")
    encontrados = []
    for transporte in transportes:
        doc = _objeto(transporte)
        d100 = _objeto(doc.get("d100") or {})
        if doc.get("chave") == chave or d100.get("CHV_CTE") == chave:
            if doc.get("chave") != chave or d100.get("CHV_CTE") != chave:
                raise ValueError("Identidade do CT-e divergente entre documento e D100")
            encontrados.append(doc)
    if len(encontrados) != 1:
        raise ValueError("CT-e a cancelar ausente ou duplicado na previa atual")
    return encontrados[0]


def validar_cancelamentos_cte(
    *, cnpj: str, competencia: str,
    declaracoes: Mapping[str, object] | None,
) -> dict[str, object]:
    """Valida declaracoes sem transformar a consulta declarada em evento XML."""
    _validar_identidade(cnpj, competencia)
    if declaracoes is None:
        declaracoes = {}
    if not isinstance(declaracoes, Mapping):
        raise ValueError("Cancelamentos CT-e precisam ser objeto")
    if declaracoes and (
        set(declaracoes) != {"cnpj_empresa", "competencia", "origem", "itens"}
        or (declaracoes.get("cnpj_empresa"), declaracoes.get("competencia"),
            declaracoes.get("origem")) != (cnpj, competencia, "DECLARADO_PELO_USUARIO")
    ):
        raise ValueError("Cancelamentos CT-e de outro CNPJ, competencia ou origem")
    itens = declaracoes.get("itens", [])
    if not isinstance(itens, list) or len(itens) > 5000:
        raise ValueError("Cancelamentos CT-e precisam ser lista de ate 5000 itens")
    vistos: set[str] = set()
    validados = []
    for raw in itens:
        if (not isinstance(raw, Mapping)
                or set(raw) - _CAMPOS_ITEM
                or not (_CAMPOS_ITEM - {"protocolo_cancelamento"}) <= set(raw)):
            raise ValueError("Declaracao de cancelamento CT-e invalida")
        chave = _chave(raw.get("chave"))
        if chave in vistos:
            raise ValueError("Cancelamento CT-e duplicado; revisar as evidencias")
        vistos.add(chave)
        if raw.get("documentacao_validada") is not True:
            raise ValueError("Cancelamento CT-e exige confirmacao documental explicita")
        data_texto, data = _data_cancelamento(raw.get("data_cancelamento"))
        contexto = _validar_contexto(raw.get("contexto"), chave, competencia, data)
        validados.append({
            "chave": chave, "data_cancelamento": data_texto,
            "referencia": _texto(raw.get("referencia")),
            "protocolo_cancelamento": _protocolo(raw.get("protocolo_cancelamento", "")),
            "documentacao_validada": True, "contexto": contexto,
        })
    return {
        "cnpj_empresa": cnpj, "competencia": competencia,
        "origem": "DECLARADO_PELO_USUARIO", "itens": validados,
    }


def registrar_cancelamento_cte(
    preview: object, *, chave: str, data_cancelamento: str,
    referencia: str, protocolo_cancelamento: str = "",
    documentacao_validada: bool = False,
) -> dict[str, object]:
    """Captura a ancora atual e devolve declaracoes mescladas, sem mutacoes."""
    dados = _objeto(preview)
    cnpj, competencia = _identidade(dados)
    chave = _chave(chave)
    declaracoes = validar_cancelamentos_cte(
        cnpj=cnpj, competencia=competencia,
        declaracoes=dados.get("cancelamentos_cte_documentados"),
    )
    doc = _alvo(dados, chave)
    d100 = _objeto(doc.get("d100") or {})
    if d100.get("COD_SIT") != "00":
        raise ValueError("Registro do cancelamento exige CT-e regular na origem XML")
    item = {
        "chave": chave, "data_cancelamento": data_cancelamento,
        "referencia": referencia, "protocolo_cancelamento": protocolo_cancelamento,
        "documentacao_validada": documentacao_validada, "contexto": _contexto(d100),
    }
    validado = validar_cancelamentos_cte(
        cnpj=cnpj, competencia=competencia,
        declaracoes={**declaracoes, "itens": [item]},
    )["itens"][0]
    for anterior in declaracoes["itens"]:
        if anterior["chave"] == chave:
            if anterior == validado:
                return declaracoes
            raise ValueError("CT-e ja possui cancelamento documentado diferente; revisar a evidencia")
    declaracoes["itens"].append(validado)
    return declaracoes


def importar_cancelamento_cte_documentado(
    preview: object, arquivo: str | Path,
) -> dict[str, object]:
    """Importa apenas a evidencia de um CT-e; nao restaura previa nem apuracao."""
    caminho = Path(arquivo)
    if caminho.stat().st_size > 256 * 1024:
        raise ValueError("Arquivo de cancelamento CT-e excede 256 KB")
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8-sig"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("Arquivo de cancelamento CT-e deve ser JSON valido") from exc
    if (not isinstance(dados, Mapping) or set(dados) - _CAMPOS_IMPORTACAO
            or not (_CAMPOS_IMPORTACAO - {"protocolo_cancelamento"}) <= set(dados)
            or dados.get("tipo") != "CANCELAMENTO_CTE_DOCUMENTADO"):
        raise ValueError("Selecione somente um arquivo CANCELAMENTO_CTE_DOCUMENTADO")
    cnpj, competencia = _identidade(preview)
    if (dados.get("cnpj_empresa"), dados.get("competencia"), dados.get("origem")) != (
        cnpj, competencia, "DECLARADO_PELO_USUARIO",
    ):
        raise ValueError("Arquivo de cancelamento CT-e pertence a outro CNPJ, competencia ou origem")
    return registrar_cancelamento_cte(
        preview, chave=dados["chave"], data_cancelamento=dados["data_cancelamento"],
        referencia=dados["referencia"],
        protocolo_cancelamento=dados.get("protocolo_cancelamento", ""),
        documentacao_validada=dados["documentacao_validada"],
    )


def _icms_d190(doc: Mapping[str, object]) -> str | None:
    grupos = doc.get("d190") or []
    if not grupos:
        return None
    total = Decimal("0.00")
    for grupo in grupos:
        valor = _objeto(grupo).get("VL_ICMS")
        if valor is None or str(valor).strip() == "" or str(valor).startswith(("REVISAR", "PENDENTE")):
            return None
        try:
            numero = Decimal(str(valor).replace(",", "."))
            if not numero.is_finite() or numero < 0 or numero != numero.quantize(Decimal("0.01")):
                raise ValueError("ICMS D190 invalido antes do cancelamento")
        except InvalidOperation as exc:
            raise ValueError("ICMS D190 invalido antes do cancelamento") from exc
        total += numero
    return f"{total:.2f}"


def _d100_cancelado(d100: Mapping[str, object]) -> dict[str, str]:
    principal = {campo: str(d100.get(campo) or "") for campo in _D100_CANCELADO}
    principal.update({"REG": "D100", "COD_SIT": "02"})
    return principal


def aplicar_cancelamentos_cte(
    preview: Mapping[str, object],
) -> tuple[dict[str, object], dict[str, object]]:
    """Suprime valores/filhos somente na copia fiscal e mantem a origem auditavel.

    Deve ser chamada depois de aplicar as correcoes C/D: estas continuam
    ancoradas ao XML original e nao precisam ser apagadas ou reescritas.
    """
    dados = _objeto(preview)
    cnpj, competencia = _identidade(dados)
    declaracoes = validar_cancelamentos_cte(
        cnpj=cnpj, competencia=competencia,
        declaracoes=dados.get("cancelamentos_cte_documentados"),
    )
    copia = deepcopy(dict(dados))
    aplicados = []
    for item in declaracoes["itens"]:
        doc = _alvo(copia, item["chave"])
        d100 = _objeto(doc.get("d100") or {})
        ja_aplicado = d100.get("COD_SIT") == "02"
        if ja_aplicado:
            # O serializador tambem recebe a memoria ja corrigida. Aceitar
            # repeticao apenas quando evidencia, ancoras e estrutura fiscal
            # continuam exatamente como ficaram na primeira aplicacao.
            anterior = doc.get("d100_antes_cancelamento")
            grupos_anteriores = doc.get("d190_antes_cancelamento")
            if (doc.get("cancelamento_cte_aplicado") != item
                    or not isinstance(anterior, Mapping)
                    or anterior.get("COD_SIT") != "00"
                    or _contexto(anterior) != item["contexto"]
                    or d100 != _d100_cancelado(anterior)
                    or doc.get("d190") != []
                    or not isinstance(grupos_anteriores, list)):
                raise ValueError("Cancelamento CT-e aplicado foi alterado; revisar evidencia e registros")
            d100 = anterior
            icms_antes = _icms_d190({"d190": grupos_anteriores})
        elif d100.get("COD_SIT") != "00":
            raise ValueError("Cancelamento CT-e exige situacao regular na origem; revise a previa")
        else:
            if _contexto(d100) != item["contexto"]:
                raise ValueError("Ancora do cancelamento CT-e alterada; revisar o documento atual")
            if doc.get("cancelamento_cte_aplicado") is not None:
                raise ValueError("Cancelamento CT-e possui estado aplicado inconsistente")
            icms_antes = _icms_d190(doc)
            # Preserva a memoria corrigida anterior. Nenhum desses campos
            # extras e serializado como registro fiscal pelo exportador.
            doc["d100_antes_cancelamento"] = deepcopy(dict(d100))
            doc["d190_antes_cancelamento"] = deepcopy(doc.get("d190") or [])
            doc["cancelamento_cte_aplicado"] = deepcopy(item)
            doc["d100"] = _d100_cancelado(d100)
            doc["d190"] = []
        aplicados.append({
            "chave": item["chave"], "numero": d100.get("NUM_DOC", ""),
            "data_cancelamento": item["data_cancelamento"],
            "protocolo_cancelamento": item["protocolo_cancelamento"],
            "referencia": item["referencia"],
            "icms_d190_antes_cancelamento": icms_antes,
            "icms_destacado_xml": str(doc.get("icms_destacado_xml") or ""),
        })
    return copia, {
        "tipo": "CANCELAMENTOS_CTE_DOCUMENTADOS_NAO_TRANSMITIR",
        "quantidade_aplicadas": len(aplicados), "aplicadas": aplicados,
        "altera_xml": False, "altera_e110": False, "apto_transmitir": False,
    }
