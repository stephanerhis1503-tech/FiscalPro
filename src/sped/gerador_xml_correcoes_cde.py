"""Correcoes assistidas estritamente documentadas nos registros C190, D100 e D190.

Nao edita XML nem inventario fiscal. Registra evidencias por chave, grupo,
campo e valor ORIGINAL; aplica exclusivamente a COPIA da previa do gerador.
Nunca presume ICMS, credito, estorno ou recolhimento e nao libera PVA.
"""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import asdict, is_dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re


CAMPOS_CORRIGIVEIS = {
    "C190": frozenset((
        "CST_ICMS", "CFOP", "ALIQ_ICMS", "VL_OPR", "VL_BC_ICMS",
        "VL_ICMS", "VL_RED_BC",
    )),
    "D100": frozenset(("TP_CTE", "COD_MUN_ORIG", "COD_MUN_DEST", "VL_BC_ICMS", "VL_ICMS")),
    "D190": frozenset((
        "CST_ICMS", "CFOP", "ALIQ_ICMS", "VL_OPR", "VL_BC_ICMS",
        "VL_ICMS", "VL_RED_BC",
    )),
}
_NUMERICOS = frozenset(("VL_OPR", "VL_BC_ICMS", "VL_ICMS", "VL_RED_BC", "ALIQ_ICMS"))
_CODIGOS = {"CST_ICMS": r"\d{3}", "CFOP": r"\d{4}",
            "TP_CTE": r"[0-3]", "COD_MUN_ORIG": r"\d{7}",
            "COD_MUN_DEST": r"\d{7}"}
_GRUPOS = {
    "C190": ("documentos", "c190"),
    "D100": ("transportes_d100", "d100"),
    "D190": ("transportes_d100", "d190"),
}
_CONTEXTO = {
    "C190": ("CST_ICMS", "CFOP", "ALIQ_ICMS"),
    "D100": ("NUM_DOC", "COD_MOD", "CHV_CTE"),
    "D190": ("CST_ICMS", "CFOP", "ALIQ_ICMS"),
}


def _objeto(valor: object) -> Mapping[str, object]:
    if isinstance(valor, Mapping):
        return valor
    if is_dataclass(valor):
        return asdict(valor)
    raise ValueError("Documento ou registro invalido na previa")


def _identidade(preview: object) -> tuple[str, str]:
    dados = _objeto(preview)
    return str(dados.get("cnpj") or ""), str(dados.get("competencia") or "")


def _ausente(valor: object) -> bool:
    if valor is None:
        return True
    texto = str(valor).strip().upper()
    return not texto or texto.startswith(("REVISAR", "PENDENTE", "NAO_CLASSIFICADO"))


def _texto(valor: object, campo: str, minimo: int = 8) -> str:
    if not isinstance(valor, str):
        raise ValueError(f"{campo}: informar texto")
    texto = valor.strip()
    if not minimo <= len(texto) <= 200 or any(c in texto for c in "|\r\n\x00"):
        raise ValueError(f"{campo}: texto de {minimo} a 200 caracteres sem separadores")
    return texto


def _valor(campo: str, valor: object) -> str:
    if campo not in set().union(*CAMPOS_CORRIGIVEIS.values()):
        raise ValueError("Campo nao autorizado para correcao assistida")
    if isinstance(valor, bool) or valor is None:
        raise ValueError(f"{campo}: valor vazio ou invalido")
    bruto = str(valor).strip()
    if campo in _CODIGOS:
        if not re.fullmatch(_CODIGOS[campo], bruto):
            raise ValueError(f"{campo}: codigo com formato invalido")
        return bruto
    if campo not in _NUMERICOS:
        raise ValueError(f"{campo}: campo nao permitido")
    try:
        numero = Decimal(bruto.replace(",", "."))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{campo}: valor numerico invalido") from exc
    if (not numero.is_finite() or numero < 0 or
            numero != numero.quantize(Decimal("0.01")) or
            (campo == "ALIQ_ICMS" and numero > 100)):
        raise ValueError(f"{campo}: numero ou aliquota invalido")
    return f"{numero:.2f}"


def _alvo(preview: Mapping[str, object], registro: str, chave: str,
          indice: int) -> Mapping[str, object]:
    colecao, nome = _GRUPOS[registro]
    documentos = preview.get(colecao) or []
    if not isinstance(documentos, list):
        raise ValueError(f"{colecao}: documentos devem ser lista")
    encontrados = []
    for doc in documentos:
        dados = _objeto(doc)
        principal = _objeto(dados.get("c100" if colecao == "documentos" else "d100") or {})
        chave_doc = str(dados.get("chave") or principal.get(
            "CHV_NFE" if colecao == "documentos" else "CHV_CTE") or "")
        if chave_doc == chave:
            encontrados.append(dados)
    if len(encontrados) != 1:
        raise ValueError("Chave ausente ou duplicada nos XMLs conferidos")
    detalhe = encontrados[0].get(nome)
    if registro == "D100":
        if indice != 0:
            raise ValueError("D100 exige indice zero")
        return _objeto(detalhe)
    if not isinstance(detalhe, list) or not 0 <= indice < len(detalhe):
        raise ValueError(f"Grupo {registro} inexistente na previa")
    return _objeto(detalhe[indice])


def _validar_itens(
    cnpj: str, competencia: str,
    declaracoes: Mapping[str, object] | None,
) -> list[dict[str, object]]:
    if not re.fullmatch(r"\d{14}", cnpj) or not re.fullmatch(
        r"(0[1-9]|1[0-2])/20\d{2}", competencia
    ):
        raise ValueError("Identificacao da correcao invalida")
    dados = declaracoes or {}
    if not isinstance(dados, Mapping):
        raise ValueError("Correcoes C/D precisam ser objeto")
    if not dados:
        return []
    if (dados.get("cnpj_empresa"), dados.get("competencia"),
            dados.get("origem")) != (
        cnpj, competencia, "DECLARADO_PELO_USUARIO"
    ):
        raise ValueError("Correcoes C/D de outro CNPJ, competencia ou origem")
    itens = dados.get("itens") or []
    # Cada CT-e pode requerer ate seis evidencias D100/D190.
    # Lotes ampliados (ex.: 83 CT-e antigos + 136 novos) excedem mil
    # registros sem qualquer irregularidade. Mantem limite de protecao.
    if not isinstance(itens, list) or len(itens) > 5000:
        raise ValueError("Correcoes C/D precisam ser lista de ate 5000 itens")
    vistos: set[tuple[str, str, int, str]] = set()
    validados: list[dict[str, object]] = []
    for n, raw in enumerate(itens, 1):
        if not isinstance(raw, Mapping):
            raise ValueError(f"Correcao {n}: item invalido")
        registro = raw.get("registro")
        campo = raw.get("campo")
        chave = raw.get("chave")
        indice = raw.get("indice")
        if registro not in CAMPOS_CORRIGIVEIS or campo not in CAMPOS_CORRIGIVEIS[registro]:
            raise ValueError(f"Correcao {n}: registro/campo nao autorizado")
        if not isinstance(chave, str) or not re.fullmatch(r"\d{44}", chave):
            raise ValueError(f"Correcao {n}: chave XML invalida")
        if isinstance(indice, bool) or not isinstance(indice, int) or not 0 <= indice <= 9999:
            raise ValueError(f"Correcao {n}: indice invalido")
        if registro == "D100" and indice != 0:
            raise ValueError(f"Correcao {n}: indice D100 deve ser zero")
        chave_item = (registro, chave, indice, campo)
        if chave_item in vistos:
            raise ValueError(f"Correcao {n}: registro/campo duplicado")
        vistos.add(chave_item)
        if raw.get("documentacao_validada") is not True:
            raise ValueError(f"Correcao {n}: falta confirmacao documental explicita")
        valor_original = raw.get("valor_original")
        if valor_original is not None and not isinstance(valor_original, str):
            raise ValueError(f"Correcao {n}: valor original invalido")
        if not _ausente(valor_original):
            raise ValueError(f"Correcao {n}: valor original preenchido nao pode ser sobreposto")
        contexto = raw.get("contexto")
        if not isinstance(contexto, Mapping) or set(contexto) != set(_CONTEXTO[registro]):
            raise ValueError(f"Correcao {n}: ancora documental do grupo ausente")
        if any(not isinstance(v, str) for v in contexto.values()):
            raise ValueError(f"Correcao {n}: ancora de grupo invalida")
        validados.append({
            "registro": registro, "chave": chave, "indice": indice, "campo": campo,
            "valor_original": valor_original or "",
            "valor_corrigido": _valor(campo, raw.get("valor_corrigido")),
            "contexto": dict(contexto),
            "referencia_documental": _texto(raw.get("referencia_documental"),
                                             "Referencia documental"),
            "justificativa": _texto(raw.get("justificativa"), "Justificativa"),
            "documentacao_validada": True,
        })
    return validados


def validar_correcoes_cde(
    *, cnpj: str, competencia: str,
    declaracoes: Mapping[str, object] | None,
) -> dict[str, object]:
    """Valida a declaracao sem confiar em valores fiscais do JSON antigo."""
    itens = _validar_itens(cnpj, competencia, declaracoes)
    return {
        "cnpj_empresa": cnpj, "competencia": competencia,
        "origem": "DECLARADO_PELO_USUARIO",
        "itens": itens,
    }


def criar_correcao_cde(
    preview: object, *, registro: str, chave: str, indice: int,
    campo: str, valor: str, referencia: str, justificativa: str,
) -> dict[str, object]:
    """Captura ancora do dado de origem; rejeita sobrescrita de valor confirmado."""
    cnpj, competencia = _identidade(preview)
    _validar_itens(cnpj, competencia, None)
    if registro not in CAMPOS_CORRIGIVEIS or campo not in CAMPOS_CORRIGIVEIS[registro]:
        raise ValueError("Registro/campo nao corrigivel nesta etapa")
    if not isinstance(chave, str) or not re.fullmatch(r"\d{44}", chave):
        raise ValueError("Chave precisa ter 44 digitos")
    if isinstance(indice, bool) or not isinstance(indice, int):
        raise ValueError("Indice de grupo invalido")
    alvo = _alvo(_objeto(preview), registro, chave, indice)
    anterior = alvo.get(campo)
    if not _ausente(anterior):
        raise ValueError(f"{registro}.{campo} ja possui valor da fonte; revisar XML, nao substituir")
    contexto = {k: str(alvo.get(k) or "") for k in _CONTEXTO[registro]}
    item = {
        "registro": registro, "chave": chave, "indice": indice, "campo": campo,
        "valor_original": str(anterior) if anterior is not None else "",
        "valor_corrigido": _valor(campo, valor),
        "contexto": contexto,
        "referencia_documental": _texto(referencia, "Referencia documental"),
        "justificativa": _texto(justificativa, "Justificativa"),
        "documentacao_validada": True,
    }
    _validar_itens(cnpj, competencia, {
        "cnpj_empresa": cnpj, "competencia": competencia,
        "origem": "DECLARADO_PELO_USUARIO", "itens": [item],
    })
    return item



def criar_correcoes_cst_d190_lote(
    preview: object, *, cst: str, referencia: str, justificativa: str,
) -> list[dict[str, object]]:
    """Prepara correcoes D190 por chave, sem modificar XML ou outros campos.

    Declaracao expressa do CST nao comprova base, ICMS ou reducao de BC.
    Cada item conserva ancora fiscal e exige confirmacao antes de aplicar.
    """
    if not re.fullmatch(r"\d{3}", cst):
        raise ValueError("CST D190 precisa ter tres digitos")
    dados = _objeto(preview)
    documentos = dados.get("transportes_d100") or []
    if not isinstance(documentos, list):
        raise ValueError("CT-e da previa invalidos")
    itens: list[dict[str, object]] = []
    for documento in documentos:
        doc = _objeto(documento)
        d100 = _objeto(doc.get("d100") or {})
        chave = str(doc.get("chave") or d100.get("CHV_CTE") or "")
        if not re.fullmatch(r"\d{44}", chave):
            raise ValueError("CT-e sem chave valida para correcao em lote")
        grupos = doc.get("d190") or []
        if not isinstance(grupos, list) or not grupos:
            raise ValueError(f"CT-e {chave}: D190 ausente")
        for indice, grupo in enumerate(grupos):
            atual = str(_objeto(grupo).get("CST_ICMS") or "").strip()
            if atual == cst:
                continue  # Ja confirmado: nao sobrescrever.
            if not _ausente(atual):
                raise ValueError(f"CT-e {chave}: CST D190 existente {atual}; conferir conflito")
            itens.append(criar_correcao_cde(
                dados, registro="D190", chave=chave, indice=indice,
                campo="CST_ICMS", valor=cst, referencia=referencia,
                justificativa=justificativa,
            ))
    return itens



def criar_correcoes_calculo_d190_lote(
    preview: object, *, referencia: str, justificativa: str,
    chaves_ja_conferidas: set[str] | frozenset[str] | None = None,
    excluir_sem_credito: bool = False,
) -> list[dict[str, object]]:
    """CST 000, BC 100%, ICMS por aliquota do CT-e e reducao zero.

    Exige confirmacao do responsavel, consistencia XML e um D190 por CT-e.
    Nao conclui apropriacao de credito no E110. Falhas interrompem TODO o
    lote sem registrar correcao parcial. CT-e cujas seis correcoes anteriores
    foram reaplicadas e verificadas podem ser ignorados sem recalculo.
    Se explicitamente autorizado, CT-e SEM_CREDITO sao excluidos deste
    calculo em lote e permanecem pendentes de tratamento fiscal individual.
    """
    dados = _objeto(preview)
    transportes = dados.get("transportes_d100") or []
    if not isinstance(transportes, list) or not transportes:
        raise ValueError("Nenhum CT-e na previa para calcular D190")
    correcoes: list[dict[str, object]] = []
    ignoradas = chaves_ja_conferidas or set()
    for transporte in transportes:
        doc = _objeto(transporte)
        principal = _objeto(doc.get("d100") or {})
        chave = str(doc.get("chave") or principal.get("CHV_CTE") or "")
        if not re.fullmatch(r"\d{44}", chave):
            raise ValueError("CT-e sem chave de 44 digitos")
        if chave in ignoradas:
            continue  # Seis correcoes ja conferidas; nao substituir evidencia.
        if doc.get("tratamento_credito") == "SEM_CREDITO":
            if excluir_sem_credito:
                continue  # Nao calcular nem preencher campos de CT-e sem credito.
            raise ValueError(
                f"CT-e {chave}: marcado SEM_CREDITO; revisar classificacao "
                "antes de escriturar base e imposto no D100/D190"
            )
        grupos = doc.get("d190") or []
        if not isinstance(grupos, list) or len(grupos) != 1:
            raise ValueError(f"CT-e {chave}: calculo exige exatamente um D190")
        analitico = _objeto(grupos[0])
        try:
            valor_operacao = Decimal(str(analitico["VL_OPR"]).replace(",", "."))
            valor_documento = Decimal(str(principal["VL_DOC"]).replace(",", "."))
            aliquota = Decimal(str(analitico["ALIQ_ICMS"]).replace(",", "."))
        except (InvalidOperation, KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"CT-e {chave}: valor/aliquota nao documentados") from exc
        if (
            any(not valor.is_finite() for valor in (valor_operacao, valor_documento, aliquota))
            or valor_operacao <= 0 or valor_operacao != valor_documento
            or aliquota <= 0 or aliquota > 100
            or valor_operacao != valor_operacao.quantize(Decimal("0.01"))
        ):
            raise ValueError(f"CT-e {chave}: VL_OPR, VL_DOC ou aliquota inconsistentes")
        base = valor_operacao
        imposto = (base * aliquota / Decimal(100)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        if analitico.get("BASE_ICMS_XML_INFORMADA"):
            xml_bc = Decimal(str(analitico["BASE_ICMS_XML"]).replace(",", "."))
            if xml_bc != base:
                raise ValueError(f"CT-e {chave}: base XML difere de 100% do servico")
        if analitico.get("ICMS_XML_INFORMADO"):
            xml_icms = Decimal(str(analitico["ICMS_DESTACADO_XML"]).replace(",", "."))
            if abs(xml_icms - imposto) > Decimal("0.01"):
                raise ValueError(f"CT-e {chave}: ICMS calculado difere do XML")
        reducao_xml = str(analitico.get("REDUCAO_BC_XML") or "").strip()
        if reducao_xml:
            try:
                if Decimal(reducao_xml.replace(",", ".")) != 0:
                    raise ValueError(f"CT-e {chave}: XML informa reducao de BC nao-zero")
            except InvalidOperation as exc:
                raise ValueError(f"CT-e {chave}: reducao XML invalida") from exc
        cst_atual = str(analitico.get("CST_ICMS") or "").strip()
        if cst_atual != "000" and not _ausente(cst_atual):
            raise ValueError(f"CT-e {chave}: CST ja preenchido diferente de 000")
        campos = [
            ("D190", "CST_ICMS", "000"),
            ("D190", "VL_BC_ICMS", f"{base:.2f}"),
            ("D190", "VL_ICMS", f"{imposto:.2f}"),
            ("D190", "VL_RED_BC", "0.00"),
            ("D100", "VL_BC_ICMS", f"{base:.2f}"),
            ("D100", "VL_ICMS", f"{imposto:.2f}"),
        ]
        for registro, campo, valor in campos:
            atual = analitico.get(campo) if registro == "D190" else principal.get(campo)
            if not _ausente(atual):
                if str(atual).replace(",", ".") != valor:
                    raise ValueError(
                        f"CT-e {chave}: {registro}.{campo} existente diverge do calculo"
                    )
                continue
            correcoes.append(criar_correcao_cde(
                dados, registro=registro, chave=chave, indice=0,
                campo=campo, valor=valor, referencia=referencia,
                justificativa=justificativa,
            ))
    return correcoes


def aplicar_correcoes_cde(
    preview: Mapping[str, object],
    declaracoes: Mapping[str, object] | None,
) -> tuple[dict[str, object], dict[str, object]]:
    """Trabalha sobre COPIA. Se XML/grupo mudou, bloqueia sem mexer no campo."""
    cnpj, competencia = _identidade(preview)
    itens = _validar_itens(cnpj, competencia, declaracoes)
    copia = deepcopy(dict(preview))
    aplicadas: list[dict[str, str]] = []
    bloqueadas: list[dict[str, str]] = []
    # Conferir todas as ancoras contra o documento ORIGINAL antes de editar a copia.
    for item in itens:
        registro, chave, campo = item["registro"], item["chave"], item["campo"]
        try:
            original = _alvo(preview, registro, chave, item["indice"])
            if str(original.get(campo) or "") != item["valor_original"]:
                raise ValueError("Valor original alterado; revisar comprovacao")
            contexto = {k: str(original.get(k) or "") for k in _CONTEXTO[registro]}
            if contexto != item["contexto"]:
                raise ValueError("Grupo analitico alterado; revisar CST/CFOP/aliquota")
        except ValueError as exc:
            bloqueadas.append({
                "chave": chave, "registro": registro, "campo": campo,
                "motivo": str(exc),
            })
            continue
        alvo_copia = _alvo(copia, registro, chave, item["indice"])
        # Mapeamento copiavel: _alvo retorna o dict dos documentos clonados.
        alvo_copia[campo] = item["valor_corrigido"]
        aplicadas.append({
            "chave": chave, "registro": registro, "campo": campo,
            "valor_corrigido": item["valor_corrigido"],
        })
    # O cancelamento comprovado atua depois das ancoras e correcoes. Assim,
    # mantem o historico C/D e nao converte cancelamento em CST sem credito.
    from src.sped.gerador_xml_cancelamento_cte import aplicar_cancelamentos_cte
    copia, cancelamentos = aplicar_cancelamentos_cte(copia)
    return copia, {
        "tipo": "CORRECOES_CDE_PRELIMINARES_NAO_TRANSMITIR",
        "total_declaradas": len(itens),
        "quantidade_aplicadas": len(aplicadas),
        "quantidade_bloqueadas": len(bloqueadas),
        "aplicadas": aplicadas, "bloqueadas": bloqueadas,
        "cancelamentos_cte": cancelamentos,
        "apto_pva": False, "apto_transmitir": False,
    }

