"""Correcoes D100/D190 propostas pelo TXT PVA, conferidas contra XML.

Nao copia TXT diretamente na EFD, nao modifica XML e nao apropria credito E110.
Propoe alteracoes apenas para campos ausentes, com ancora documental por chave.
"""
from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from src.sped.gerador_xml_correcoes_cde import (
    _ausente, criar_correcao_cde, validar_correcoes_cde,
)
from src.sped.gerador_xml_referencia_pva import ReferenciaPVA

_CAMPOS_D190 = (
    "CST_ICMS", "CFOP", "ALIQ_ICMS", "VL_OPR",
    "VL_BC_ICMS", "VL_ICMS", "VL_RED_BC",
)
_CAMPOS_CORRIGIVEIS_D190 = (
    "CST_ICMS", "VL_BC_ICMS", "VL_ICMS", "VL_RED_BC",
)
_CAMPOS_D100 = ("VL_BC_ICMS", "VL_ICMS")
_CAMPOS_NUMERICOS = (
    "ALIQ_ICMS", "VL_OPR", "VL_BC_ICMS", "VL_ICMS", "VL_RED_BC",
)
_CENTAVO = Decimal("0.01")


def _numero(valor: object, campo: str) -> Decimal:
    if valor is None or not str(valor).strip():
        raise ValueError(f"{campo}: valor ausente no TXT/CT-e")
    try:
        n = Decimal(str(valor).strip().replace(",", "."))
    except InvalidOperation as exc:
        raise ValueError(f"{campo}: valor numerico invalido") from exc
    if not n.is_finite() or n < 0 or n != n.quantize(_CENTAVO):
        raise ValueError(f"{campo}: valor invalido ou mais de 2 casas")
    return n


def _igual(campo: str, a: object, b: object) -> bool:
    if campo in _CAMPOS_NUMERICOS:
        return _numero(a, campo) == _numero(b, campo)
    return str(a).strip() == str(b).strip()


def preparar_correcoes_d190_pva(
    referencia: ReferenciaPVA,
    previa: Mapping[str, object],
    *,
    declaracoes_atuais: Mapping[str, object],
    referencia_documental: str,
    conferencia_fiscal_confirmada: bool = False,
) -> tuple[dict[str, object], dict[str, object]]:
    """Gera candidato unico para TODOS os CT-e; falhas bloqueiam lote inteiro.

    A confirmacao deve abranger o tratamento de credito do tomador e os
    documentos de suporte, nao apenas a coincidencia numerica com o PVA.
    """
    if not conferencia_fiscal_confirmada:
        raise ValueError("Confirme o tratamento fiscal do tomador e os CT-e")
    if referencia.alertas:
        raise ValueError("TXT PVA com alertas; revise antes de usar como referencia")
    if (
        previa.get("cnpj"), previa.get("competencia"), previa.get("uf")
    ) != (referencia.cnpj, referencia.competencia, referencia.uf):
        raise ValueError("CNPJ, competencia ou UF divergente entre PVA e XMLs")
    if not referencia_documental or not referencia_documental.strip():
        raise ValueError("Informe a referencia dos documentos fiscais conferidos")
    docs = previa.get("transportes_d100") or []
    if not isinstance(docs, list) or not docs:
        raise ValueError("Sem CT-e na previa XML")
    por_chave: dict[str, Mapping[str, object]] = {}
    for doc in docs:
        if not isinstance(doc, Mapping) or not isinstance(doc.get("d100"), Mapping):
            raise ValueError("CT-e XML com estrutura invalida")
        chave = str(doc.get("chave") or doc["d100"].get("CHV_CTE") or "")
        if len(chave) != 44 or not chave.isdigit() or chave in por_chave:
            raise ValueError("Chave CT-e invalida ou duplicada na previa")
        if doc.get("tratamento_credito") == "SEM_CREDITO":
            raise ValueError(
                f"CT-e {chave}: declarado SEM_CREDITO; nao importar BC/ICMS para o D190"
            )
        por_chave[chave] = doc
    if set(por_chave) != set(referencia.chaves_d100):
        raise ValueError("Chaves dos CT-e divergem do PVA; confira o lote")
    if set(por_chave) != set(referencia.d190_por_chave):
        raise ValueError("D190 do TXT PVA nao corresponde aos CT-e da previa")
    if not isinstance(declaracoes_atuais, Mapping):
        raise ValueError("Declaracoes C/D invalidas")
    if any(declaracoes_atuais.get(x) != v for x, v in (
        ("cnpj_empresa", referencia.cnpj),
        ("competencia", referencia.competencia),
        ("origem", "DECLARADO_PELO_USUARIO"),
    )):
        raise ValueError("Correcoes C/D pertencem a outro estabelecimento/periodo")

    anteriores = list(declaracoes_atuais.get("itens") or [])
    anteriores_por_campo = {
        (x["registro"], x["chave"], x["indice"], x["campo"]): x
        for x in anteriores
    }
    propostas: list[dict[str, object]] = []
    valores_tributarios: list[Decimal] = []
    d190_conferidos = 0
    d100_pendentes = 0

    for chave, doc in sorted(por_chave.items()):
        origem = doc.get("d190") or []
        pva = referencia.d190_por_chave[chave]
        if not isinstance(origem, list) or len(origem) != 1 or len(pva) != 1:
            raise ValueError(f"CT-e {chave}: exige 1 D190 em cada fonte")
        xml_d190, pva_d190 = origem[0], pva[0]
        xml_d100 = doc["d100"]
        pva_d100 = referencia.d100_por_chave.get(chave)
        if not isinstance(xml_d190, Mapping) or not isinstance(pva_d100, Mapping):
            raise ValueError(f"CT-e {chave}: D190 ou D100 PVA ausente")
        for campo in ("CFOP", "ALIQ_ICMS", "VL_OPR"):
            if not _igual(campo, xml_d190.get(campo), pva_d190.get(campo)):
                raise ValueError(
                    f"CT-e {chave}: {campo} no PVA difere do candidato XML"
                )

        base = _numero(pva_d190.get("VL_BC_ICMS"), f"{chave}.BC PVA")
        imposto = _numero(pva_d190.get("VL_ICMS"), f"{chave}.ICMS PVA")
        reducao = _numero(pva_d190.get("VL_RED_BC"), f"{chave}.RED PVA")
        operacao = _numero(xml_d190.get("VL_OPR"), f"{chave}.VL_OPR")
        aliquota = _numero(xml_d190.get("ALIQ_ICMS"), f"{chave}.ALIQUOTA")
        if base != operacao or reducao != 0:
            raise ValueError(
                f"CT-e {chave}: base integral e reducao zero nao confirmadas"
            )
        esperado = (base * aliquota / Decimal("100")).quantize(
            _CENTAVO, rounding=ROUND_HALF_UP
        )
        if abs(esperado - imposto) > _CENTAVO:
            raise ValueError(f"CT-e {chave}: ICMS do PVA diverge da aliquota do XML")
        if xml_d190.get("BASE_ICMS_XML_INFORMADA") is True:
            if _numero(xml_d190.get("BASE_ICMS_XML"), "BC XML") != base:
                raise ValueError(f"CT-e {chave}: base PVA diverge do XML original")
        if xml_d190.get("ICMS_XML_INFORMADO") is True:
            if _numero(xml_d190.get("ICMS_DESTACADO_XML"), "ICMS XML") != imposto:
                raise ValueError(f"CT-e {chave}: ICMS PVA diverge do XML original")
        reducao_xml = xml_d190.get("REDUCAO_BC_XML")
        if reducao_xml not in (None, "") and _numero(reducao_xml, "REDUCAO XML") != 0:
            raise ValueError(f"CT-e {chave}: XML informa reducao da base")
        if pva_d190.get("CST_ICMS") != "000":
            raise ValueError(f"CT-e {chave}: CST PVA difere de 000; revisar manualmente")
        valores_tributarios.append(imposto)
        d190_conferidos += 1

        # O D100 nao pode ser fabricado a partir do D190: so aceita
        # os campos se estiverem expressos no proprio D100 do TXT.
        for campo in _CAMPOS_D100:
            v_pva = pva_d100.get(campo)
            if not str(v_pva or "").strip():
                d100_pendentes += 1
                continue
            alvo = base if campo == "VL_BC_ICMS" else imposto
            if _numero(v_pva, f"D100.{campo}") != alvo:
                raise ValueError(
                    f"CT-e {chave}: D100.{campo} no PVA diverge do D190"
                )

        for registro, candidatos, campos in (
            ("D190", xml_d190, _CAMPOS_CORRIGIVEIS_D190),
            ("D100", xml_d100, _CAMPOS_D100),
        ):
            pva_linha = pva_d190 if registro == "D190" else pva_d100
            for campo in campos:
                v_pva = pva_linha.get(campo)
                if registro == "D100" and not str(v_pva or "").strip():
                    continue
                if not str(v_pva or "").strip():
                    raise ValueError(f"CT-e {chave}: {registro}.{campo} ausente no PVA")
                ja_existe = candidatos.get(campo)
                identificador = (registro, chave, 0, campo)
                existente = anteriores_por_campo.get(identificador)
                if not _ausente(ja_existe):
                    if not _igual(campo, ja_existe, v_pva):
                        raise ValueError(f"CT-e {chave}: {registro}.{campo} ja preenchido e divergente")
                    if existente is not None:
                        raise ValueError(f"CT-e {chave}: correcao redundante {registro}.{campo}")
                    continue
                if existente is not None:
                    if not _igual(campo, existente["valor_corrigido"], v_pva):
                        raise ValueError(
                            f"CT-e {chave}: correcao anterior conflita com o TXT PVA"
                        )
                    continue
                propostas.append(criar_correcao_cde(
                    previa, registro=registro, chave=chave, indice=0,
                    campo=campo, valor=str(v_pva),
                    referencia=referencia_documental,
                    justificativa="D100/D190 conferido por chave no TXT PVA e CT-e XML",
                ))

    dados = {
        **dict(declaracoes_atuais),
        "itens": [*anteriores, *propostas],
    }
    if len(propostas) + len(anteriores) > 1000:
        raise ValueError("Limite de correcoes C/D excedido")
    validar_correcoes_cde(
        cnpj=referencia.cnpj, competencia=referencia.competencia,
        declaracoes=dados,
    )
    return dados, {
        "ctes_conferidos": d190_conferidos,
        "campos_novos": len(propostas),
        "total_icms_conferido": f"{sum(valores_tributarios, Decimal('0')):.2f}",
        "campos_d100_ausentes_no_pva": d100_pendentes,
        "credito_e110_apropriado": False,
    }
