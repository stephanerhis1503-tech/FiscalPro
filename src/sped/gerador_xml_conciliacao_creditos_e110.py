"""Auditoria read-only da origem do credito E110: C190 entradas x CT-e D190.

Nao cria nem altera E110, CFOP, CST, GNRE, D190 ou credito. A igualdade
aritmetica do PVA nao prova legitimidade de credito tributario.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation

from src.sped.gerador_xml_txt_rascunho import _dados
from src.sped.gerador_xml_correcoes_cde import aplicar_correcoes_cde


def _dinheiro(valor: object, campo: str) -> Decimal:
    if valor is None or str(valor).strip() == "":
        raise ValueError(f"{campo}: campo vazio, nao foi tratado como zero")
    try:
        numero = Decimal(str(valor).strip().replace(",", "."))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{campo}: valor invalido") from exc
    if (not numero.is_finite() or numero < 0
            or numero != numero.quantize(Decimal("0.01"))):
        raise ValueError(f"{campo}: valor monetario invalido")
    return numero


def _fmt(valor: Decimal) -> str:
    return f"{valor:.2f}".replace(".", ",")


def auditar_origens_credito_e110(preview: object) -> dict[str, object]:
    """Compara valores ESCRITURADOS no C190/D190 com potencial de CT-e.

    O potencial e uma triagem, nao uma homologacao. CT-e em status
    REVISAR_NFE_CANCELADA e similares sao explicitamente listados.
    A memoria origem permanece inalterada.
    """
    origem = _dados(preview)
    dados, correcoes = aplicar_correcoes_cde(
        origem, origem.get("correcoes_cde_documentadas"),
    )
    if correcoes["quantidade_bloqueadas"]:
        raise ValueError(
            "Correcoes C/D bloqueadas; a soma de creditos seria incompleta"
        )
    triagens = (
        preview.get("triagem_creditos_cte")
        if isinstance(preview, Mapping)
        else getattr(preview, "triagem_creditos_cte", None)
    )
    if not isinstance(triagens, list):
        raise ValueError("Triagem dos creditos CT-e nao disponivel na previa")
    por_chave: dict[str, Mapping[str, object]] = {}
    for item in triagens:
        if not isinstance(item, Mapping):
            raise ValueError("Triagem CT-e contem entrada invalida")
        chave = str(item.get("chave") or "")
        if not chave or chave in por_chave:
            raise ValueError("Triagem CT-e com chave duplicada ou vazia")
        por_chave[chave] = item

    icms_entradas = Decimal("0.00")
    entradas_por_cfop = defaultdict(lambda: Decimal("0.00"))
    entradas_sinalizadas: list[dict[str, str]] = []
    for nota in dados.get("documentos") or []:
        c100 = nota.get("c100") or {}
        if c100.get("IND_OPER") != "0" or c100.get("COD_SIT") != "00":
            continue
        chave = str(nota.get("chave") or c100.get("CHV_NFE") or "")
        total_nota = Decimal("0.00")
        for grupo in nota.get("c190") or []:
            cfop = str(grupo.get("CFOP") or "")
            valor = _dinheiro(grupo.get("VL_ICMS"), f"NF-e {chave[-12:]} C190")
            entradas_por_cfop[cfop] += valor
            total_nota += valor
        icms_entradas += total_nota
        if total_nota:
            entradas_sinalizadas.append({
                "numero": str(c100.get("NUM_DOC") or ""),
                "chave": chave,
                "icms_destacado": f"{total_nota:.2f}",
                "cfops": ",".join(sorted({
                    str(g.get("CFOP") or "") for g in nota.get("c190") or []
                })),
            })

    soma_d190 = Decimal("0.00")
    soma_potencial = Decimal("0.00")
    soma_d190_potencial = Decimal("0.00")
    quantidade_cte = 0
    sem_credito = 0
    cancelados = []
    situacoes: Counter[str] = Counter()
    alertas: list[dict[str, str]] = []
    valor_alertas = Decimal("0.00")
    vistos: set[str] = set()
    for transporte in dados.get("transportes_d100") or []:
        chave = str(transporte.get("chave") or "")
        if chave in vistos or chave not in por_chave:
            raise ValueError("CT-e duplicado ou sem triagem de credito correspondente")
        vistos.add(chave)
        quantidade_cte += 1
        triagem = por_chave[chave]
        situacao = str(triagem.get("situacao") or "")
        grupos = transporte.get("d190") or []
        if (transporte.get("d100") or {}).get("COD_SIT") in {"02", "03"}:
            if grupos:
                raise ValueError(f"CT-e {chave[-12:]} cancelado possui D190 indevido")
            situacoes["CANCELADO_DOCUMENTADO"] += 1
            cancelados.append({
                "chave": chave,
                "numero": str((transporte.get("d100") or {}).get("NUM_DOC") or ""),
                "icms_xml": str(transporte.get("icms_destacado_xml") or ""),
                "referencia": str((transporte.get("cancelamento_cte_aplicado") or {}).get("referencia") or ""),
            })
            # Ausencia de D190 e exigida para o cancelado. Seu destaque
            # original continua auditavel, sem compor soma nem potencial.
            continue
        situacoes[situacao] += 1
        if not grupos:
            raise ValueError(f"CT-e {chave[-12:]} sem D190")
        icms_d190 = sum((
            _dinheiro(g.get("VL_ICMS"), f"CT-e {chave[-12:]} D190")
            for g in grupos
        ), Decimal("0.00"))
        soma_d190 += icms_d190
        potencial = triagem.get("credito_potencial")
        if potencial is not None and str(potencial).strip():
            soma_potencial += _dinheiro(potencial, f"CT-e {chave[-12:]} potencial")
        if situacao == "POTENCIAL_CONDICIONADO":
            soma_d190_potencial += icms_d190
        if transporte.get("tratamento_credito") == "SEM_CREDITO":
            sem_credito += 1
        if situacao != "POTENCIAL_CONDICIONADO" and icms_d190:
            valor_alertas += icms_d190
            alertas.append({
                "numero": str((transporte.get("d100") or {}).get("NUM_DOC") or ""),
                "chave": chave,
                "situacao": situacao or "TRIAGEM_SEM_STATUS",
                "icms_d190": f"{icms_d190:.2f}",
                "icms_xml": str(transporte.get("icms_destacado_xml") or ""),
                "nfe_vinculadas": ", ".join(str(k)[-12:] for k in transporte.get("nfe_referenciadas") or []),
            })
    if vistos != set(por_chave):
        raise ValueError("Triagem CT-e nao corresponde ao lote de D190 corrigidos")
    diferenca = soma_d190 - soma_potencial
    return {
        "cnpj": str(dados.get("cnpj") or ""),
        "competencia": str(dados.get("competencia") or ""),
        "correcoes_aplicadas": correcoes["quantidade_aplicadas"],
        "correcoes_bloqueadas": correcoes["quantidade_bloqueadas"],
        "quantidade_cte": quantidade_cte,
        "cte_sem_credito": sem_credito,
        "cte_cancelados": len(cancelados),
        "ctes_cancelados_documentados": cancelados,
        "situacoes_cte": dict(situacoes),
        "icms_c190_entradas": f"{icms_entradas:.2f}",
        "entradas_por_cfop": {k: f"{v:.2f}" for k, v in sorted(entradas_por_cfop.items())},
        "entradas_com_icms": entradas_sinalizadas,
        "icms_d190_escriturado": f"{soma_d190:.2f}",
        "icms_d190_potencial": f"{soma_d190_potencial:.2f}",
        "credito_potencial_cte": f"{soma_potencial:.2f}",
        "diferenca_d190_menos_potencial": f"{diferenca:.2f}",
        "d190_nao_potenciais_com_icms": alertas,
        "icms_d190_nao_potenciais": f"{valor_alertas:.2f}",
        "total_aritmetico_c190_mais_d190": f"{icms_entradas + soma_d190:.2f}",
        "total_potencial_entradas_mais_cte": f"{icms_entradas + soma_potencial:.2f}",
        "credito_apropriado_e110": None,
        "altera_memoria": False,
        "apto_transmitir": False,
    }


def formatar_auditoria_origens_credito_e110(dados: Mapping[str, object]) -> str:
    linhas = [
        "ORIGEM DOS VALORES DE ICMS - ENTRADAS C190 X CT-e D190",
        "SOMENTE LEITURA / NENHUM CREDITO APROPRIADO",
        f"CNPJ {dados['cnpj']} | {dados['competencia']}",
        f"Correcoes C/D aplicadas: {dados['correcoes_aplicadas']}; bloqueadas: {dados['correcoes_bloqueadas']}",
        "",
        "1) ICMS destacado nas NF-e de entrada (nao equivale a credito): "
        f"R$ {_fmt(Decimal(dados['icms_c190_entradas']))}",
    ]
    for cfop, valor in dados["entradas_por_cfop"].items():
        if Decimal(valor):
            linhas.append(f"  CFOP {cfop}: R$ {_fmt(Decimal(valor))}")
    linhas.extend((
        "2) ICMS efetivamente escrito nos D190 corrigidos dos CT-e: "
        f"R$ {_fmt(Decimal(dados['icms_d190_escriturado']))}",
        "3) Credito POTENCIAL CONDICIONADO da triagem CT-e: "
        f"R$ {_fmt(Decimal(dados['credito_potencial_cte']))}",
        "4) Diferenca D190 menos potencial: "
        f"R$ {_fmt(Decimal(dados['diferenca_d190_menos_potencial']))}",
        "5) Soma somente aritmetica C190 entradas + D190: "
        f"R$ {_fmt(Decimal(dados['total_aritmetico_c190_mais_d190']))}",
        "6) Soma documental C190 entradas + potencial CT-e: "
        f"R$ {_fmt(Decimal(dados['total_potencial_entradas_mais_cte']))}",
        f"CT-e analisados: {dados['quantidade_cte']}; "
        f"declarados SEM_CREDITO: {dados['cte_sem_credito']}; "
        f"cancelados documentados: {dados.get('cte_cancelados', 0)}",
        "",
        "CT-e com ICMS em D190 mas fora da triagem POTENCIAL_CONDICIONADO:",
    ))
    itens = dados["d190_nao_potenciais_com_icms"]
    if itens:
        for item in itens:
            linhas.append(
                f"  CT-e {item['numero']} | {item['situacao']} | "
                f"ICMS D190 R$ {_fmt(Decimal(item['icms_d190']))} | "
                f"XML R$ {item['icms_xml']} | chave {item['chave']}"
            )
    else:
        linhas.append("  Nenhum CT-e desse grupo possui VL_ICMS positivo em D190.")
    if dados.get("ctes_cancelados_documentados"):
        linhas.extend(("", "CT-e cancelados documentados, sem valores no D100 e sem D190:"))
        for item in dados["ctes_cancelados_documentados"]:
            linhas.append(
                f"  CT-e {item['numero']} | ICMS original XML R$ {item['icms_xml']} | "
                f"chave {item['chave']} | {item['referencia']}"
            )
    linhas.extend((
        "",
        "Lancar credito exige exame fiscal do tomador, operacao, custos e "
        "cancelamentos. O PVA conferir somas nao comprova direito ao credito.",
        "Esta consulta nao altera a sessao. Correcoes e cancelamentos ja "
        "documentados foram considerados somente em copia; E110 e XML preservados.",
        "NAO ASSINAR OU TRANSMITIR a EFD parcial.",
    ))
    return "\n".join(linhas)

