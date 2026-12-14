"""Triagem do direito ao credito do ICMS de CT-e tomados (SP/RPA).

Fontes orientativas: RICMS/SP art. 61 e Respostas a Consulta
32506/2025 (publicada 22/06/2026) e 33354/2026 (15/05/2026).
Nao classifica integralmente o direito, nao apropria valores nem gera TXT.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Iterable, Mapping

from src.sped.gerador_xml_cte import PreviaCTe
from src.sped.gerador_xml_resumo_trajetos_cte import consolidar_trajetos_cte, formatar_resumo_trajetos_cte
from src.sped.gerador_xml_inventario import DocumentoXML

FONTE_SEFAZ_SP = "https://legislacao.fazenda.sp.gov.br/Paginas/RC32506_2025.aspx"
CUSTEIO_FRETE_CTE = frozenset({"NAO_INFORMADO", "DESCONTO_REPASSE_DECLARADO"})


def _dec(valor: str) -> Decimal:
    try:
        numero = Decimal(str(valor or "0"))
        if not numero.is_finite() or numero < 0:
            raise InvalidOperation
        return numero
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"Valor fiscal invalido: {valor!r}") from exc


def _moeda(valor: Decimal) -> str:
    return str(valor.quantize(Decimal("0.01")))


@dataclass
class TriagemCreditoCTe:
    chave: str
    situacao: str
    icms_destacado_xml: str
    credito_potencial: str | None
    credito_apropriado: None = None
    custeio_frete: str = "NAO_INFORMADO"
    informacoes_declaradas: list[str] = field(default_factory=list)
    nfe_vinculadas: list[str] = field(default_factory=list)
    requisitos_atendidos_xml: list[str] = field(default_factory=list)
    verificacoes_pendentes: list[str] = field(default_factory=list)
    impedimentos_ou_alertas: list[str] = field(default_factory=list)
    fonte_legal: str = FONTE_SEFAZ_SP

    def como_dict(self) -> dict:
        return asdict(self)


def analisar_credito_cte(
    cte: PreviaCTe,
    doc_cte: DocumentoXML,
    nfes_saida_previas: Iterable[object],
    cnpj_estabelecimento: str,
    custeio_frete: str = "NAO_INFORMADO",
) -> TriagemCreditoCTe:
    """Triagem conservadora: nenhum caminho altera E110 ou D100/D190.

    A existencia de um imposto destacado nao prova efetiva contratacao/pagamento,
    regularidade do transportador ou a manutencao do credito em casos de ST,
    isencao, reducao de base ou operacoes nao tributadas.
    """
    if custeio_frete not in CUSTEIO_FRETE_CTE:
        raise ValueError("Modalidade de custeio do CT-e nao reconhecida")
    icms = _dec(cte.icms_destacado_xml)
    requisitos: list[str] = []
    pendencias: list[str] = []
    alertas: list[str] = []
    declaracoes: list[str] = []
    if custeio_frete == "DESCONTO_REPASSE_DECLARADO":
        declaracoes.append(
            "O tomador informou que o frete e descontado dos repasses do marketplace; extrato nao analisado."
        )
        pendencias.append(
            "Obter extrato ou demonstrativo financeiro da plataforma que comprove o desconto do frete suportado pelo tomador."
        )
    nfe_relacionadas = list(cte.nfe_referenciadas)
    resultado = TriagemCreditoCTe(
        chave=cte.chave, situacao="REVISAR",
        icms_destacado_xml=_moeda(icms), credito_potencial=None,
        custeio_frete=custeio_frete, informacoes_declaradas=declaracoes,
        nfe_vinculadas=nfe_relacionadas,
        requisitos_atendidos_xml=requisitos,
        verificacoes_pendentes=pendencias,
        impedimentos_ou_alertas=alertas,
    )

    if cte.tratamento_credito == "SEM_CREDITO":
        resultado.situacao = "SEM_CREDITO_DECLARADO"
        alertas.append("Tomador informou sem credito; manter destaque apenas para auditoria.")
        return resultado

    if doc_cte.modelo != "57" or doc_cte.direcao != "ENTRADA":
        alertas.append("Documento nao reconhecido como CT-e tomado pelo estabelecimento.")
        return resultado
    if doc_cte.tomador_cnpj != cnpj_estabelecimento:
        alertas.append("CNPJ tomador nao corresponde ao estabelecimento da EFD.")
        return resultado
    requisitos.append("CNPJ da filial identificado como tomador no CT-e.")
    if cte.d100.get("COD_SIT") != "00":
        alertas.append("CT-e sem autorizacao confirmada na previa.")
        return resultado
    requisitos.append("CT-e autorizado na previa XML.")

    if icms == 0:
        resultado.situacao = "SEM_ICMS_DESTACADO"
        alertas.append("CT-e sem ICMS destacado: nao estimar credito.")
        return resultado

    uf_ini, uf_fim = doc_cte.uf_inicio_prestacao, doc_cte.uf_fim_prestacao
    if not uf_ini or not uf_fim:
        pendencias.append("Conferir UF de inicio e fim da prestacao.")
    else:
        requisitos.append("UF de origem/destino da prestacao identificadas.")
    if cte.d100.get("SERVICO_MESMO_MUNICIPIO") == "SIM":
        resultado.situacao = "REVISAR_SERVICO_MUNICIPAL"
        alertas.append("Inicio e fim no mesmo municipio: conferir ISS/ICMS; credito nao sugerido.")
        return resultado

    if not nfe_relacionadas:
        alertas.append("CT-e sem NF-e vinculada para comprovar operacao de revenda.")
        return resultado

    notas = {
        item.chave: item for item in nfes_saida_previas
        if hasattr(item, "chave") and hasattr(item, "c100")
    }
    if any(chave not in notas for chave in nfe_relacionadas):
        pendencias.append("Uma ou mais NF-e transportadas nao estao no lote de XMLs.")
        alertas.append("Tributacao de todas as vendas vinculadas nao comprovada; nao estimar credito.")
        return resultado

    canceladas = [
        chave for chave in nfe_relacionadas
        if notas[chave].c100.get("COD_SIT") == "02"
    ]
    if canceladas:
        resultado.situacao = "REVISAR_NFE_CANCELADA"
        alertas.append(
            "CT-e vinculado a NF-e cancelada na SEFAZ: "
            + ", ".join(canceladas)
            + ". Nao considerar credito potencial automaticamente; "
            "verificar se houve prestacao efetiva e qual tratamento do frete."
        )
        return resultado

    grupos: list[dict] = []
    for chave in nfe_relacionadas:
        nota = notas.get(chave)
        if nota is None:
            continue
        if nota.c100.get("IND_OPER") != "1" or nota.c100.get("COD_SIT") != "00":
            alertas.append(f"NF-e {chave}: saida nao autorizada/nao reconhecida.")
            continue
        grupos.extend(nota.c190)
    if not grupos:
        alertas.append("Nao ha itens de venda autorizada para analisar tributacao de saida.")
        return resultado

    if not any(_dec(g.get("VL_ICMS", "0")) > 0 for g in grupos):
        resultado.situacao = "REVISAR_SAIDA_SEM_ICMS"
        alertas.append("NF-e relacionada sem ICMS de saida destacado: verificar vedacao/estorno.")
        return resultado

    if any(_dec(g.get("VL_ICMS", "0")) == 0 for g in grupos):
        resultado.situacao = "REVISAR_TRIBUTACAO_MISTA"
        alertas.append("Saida com grupos sem ICMS proprio: conferir ST, isencao e reducao.")
        return resultado

    if any(
        not str(g.get("CFOP", "")).startswith(("5", "6", "7"))
        for g in grupos
    ):
        alertas.append("CFOP de venda inesperado: rever natureza da operacao.")
        return resultado

    requisitos.append("NF-e de venda vinculada com ICMS proprio destacado.")
    resultado.situacao = "POTENCIAL_CONDICIONADO"
    resultado.credito_potencial = _moeda(icms)
    pendencias.extend((
        "Conferir contratacao e responsabilidade pelo pagamento do frete, inclusive comprovantes do marketplace.",
        "Confirmar regime/regularidade do prestador e validade do credito no CT-e.",
        "Revisar ST, incentivos e eventuais vedacoes/estornos da mercadoria e do frete.",
        "Conferir valores admitidos e autorizacao fiscal antes de escriturar D100/D190/E110.",
    ))
    if not cte.d100.get("DT_A_P"):
        pendencias.append("Confirmar data de aquisicao/prestacao para o D100.")
    return resultado


def resumir_creditos_cte(analises: Iterable[TriagemCreditoCTe]) -> dict:
    itens = list(analises)
    potencial = sum((_dec(x.credito_potencial) for x in itens if x.credito_potencial), Decimal("0"))
    destacado = sum((_dec(x.icms_destacado_xml) for x in itens), Decimal("0"))
    return {
        "qtd_cte_analisados": len(itens),
        "qtd_credito_potencial_condicionado": sum(x.situacao == "POTENCIAL_CONDICIONADO" for x in itens),
        "qtd_custeio_desconto_repasses_declarado": sum(x.custeio_frete == "DESCONTO_REPASSE_DECLARADO" for x in itens),
        "icms_destacado_xml": _moeda(destacado),
        "credito_potencial_condicionado": _moeda(potencial),
        "credito_apropriado": None,
        "observacao": "Estimativa condicionada; nao lancar em E110 sem documentos e aprovacao fiscal.",
    }


def montar_painel_conferencia_cte(
    ctes: Iterable[PreviaCTe],
    triagens: Iterable[Mapping[str, object]],
    *,
    cnpj: str,
    competencia: str,
    documentos_inventario: Iterable[DocumentoXML] | None = None,
) -> str:
    """Exibe CT-e por chave em uma aba somente leitura.

    Dados fiscais do XML sao EVIDENCIA, nao campos homologados do D100/D190.
    O painel nao toma decisoes, nao apropria credito e nao modifica a previa.
    """
    documentos = sorted(
        list(ctes),
        key=lambda c: (str(c.d100.get("DT_DOC", "")), str(c.d100.get("NUM_DOC", "")), c.chave),
    )
    por_chave_xml: dict[str, DocumentoXML] = {}
    for documento_xml in documentos_inventario or ():
        if documento_xml.modelo != "57":
            continue
        if documento_xml.chave in por_chave_xml:
            raise ValueError("CT-e duplicado no inventario usado para conferir o trajeto")
        por_chave_xml[documento_xml.chave] = documento_xml
    mapa_triagem: dict[str, Mapping[str, object]] = {}
    for t in triagens:
        chave = t.get("chave", "")
        if not isinstance(chave, str) or not chave or chave in mapa_triagem:
            raise ValueError("Chave de triagem CT-e vazia ou duplicada")
        mapa_triagem[chave] = t
    chaves = {doc.chave for doc in documentos}
    if len(chaves) != len(documentos):
        raise ValueError("CT-e duplicado no painel")
    if set(mapa_triagem) != chaves:
        raise ValueError("Triagem CT-e nao corresponde a lista de documentos")

    frete = sum((_dec(c.d100.get("VL_DOC", "")) for c in documentos), Decimal("0"))
    destacado = sum((_dec(c.icms_destacado_xml) for c in documentos), Decimal("0"))
    condicionado = sum((
        _dec(mapa_triagem[c.chave]["credito_potencial"])
        for c in documentos if mapa_triagem[c.chave].get("credito_potencial") is not None
    ), Decimal("0"))
    ctes_nfe_cancelada = [
        c for c in documentos
        if mapa_triagem[c.chave].get("situacao") == "REVISAR_NFE_CANCELADA"
    ]
    icms_cte_nfe_cancelada = sum(
        (_dec(c.icms_destacado_xml) for c in ctes_nfe_cancelada), Decimal("0")
    )
    cfops = Counter(
        str(c.d190[0].get("CFOP") or "REVISAR") if c.d190 else "SEM D190"
        for c in documentos
    )
    aliquotas = Counter(
        str(c.d190[0].get("ALIQ_ICMS") or "REVISAR") if c.d190 else "SEM D190"
        for c in documentos
    )
    linhas = [
        "CONFERENCIA ASSISTIDA DE CT-e - SOMENTE LEITURA / NAO TRANSMITIR",
        f"Estabelecimento: {cnpj}  |  Competencia: {competencia}",
        f"CT-e: {len(documentos)}  |  Frete documental: R$ {_moeda(frete).replace('.', ',')}",
        f"ICMS destacado no XML: R$ {_moeda(destacado).replace('.', ',')}",
        f"Credito potencial CONDICIONADO: R$ {_moeda(condicionado).replace('.', ',')}",
        f"CT-e vinculados a NF-e cancelada, para revisao: {len(ctes_nfe_cancelada)} "
        f"| ICMS destacado nesses CT-e: R$ {_moeda(icms_cte_nfe_cancelada).replace('.', ',')}",
        "Cancelamento de NF-e nao cancela automaticamente o CT-e nem decide o direito ao credito.",
        "ICMS efetivamente apropriado: NAO DEFINIDO (nenhum lancamento)",
        "CST do CT-e no XML NAO e o CST validado para o D190 da filial.",
        "Confirmacao financeira por declaracao NAO equivale a comprovante.",
        "CFOPs candidatos: " + ", ".join(
            f"{cfop}: {qtde}" for cfop, qtde in sorted(cfops.items())
        ),
        "Aliquotas do XML: " + ", ".join(
            f"{aliquota}%: {qtde}" for aliquota, qtde in sorted(aliquotas.items())
        ),
        "Validacao de CFOP exige UF inicial e final da prestacao; "
        "a UF do emissor do CT-e nao determina o CFOP.",
        "",
    ]
    if not documentos:
        return "\n".join([*linhas, "Nenhum CT-e identificado nesta previa."])
    if documentos_inventario is not None:
        resumo_trajetos = consolidar_trajetos_cte(documentos, por_chave_xml.values())
        linhas.extend((formatar_resumo_trajetos_cte(resumo_trajetos), ""))
    for idx, doc in enumerate(documentos, 1):
        t = mapa_triagem[doc.chave]
        analitico = doc.d190[0] if doc.d190 else {}
        data = str(doc.d100.get("DT_A_P") or "NAO CONFIRMADA")
        situacao = str(t.get("situacao", "REVISAR"))
        valor_potencial = t.get("credito_potencial")
        potencial = (
            f"R$ {str(valor_potencial).replace('.', ',')}"
            if valor_potencial is not None else "NAO ESTIMADO"
        )
        custeio = t.get("custeio_frete", "NAO_INFORMADO")
        nfe_relacionadas = list(doc.nfe_referenciadas)
        origem = por_chave_xml.get(doc.chave)
        uf_inicio = str(origem.uf_inicio_prestacao or "") if origem else ""
        uf_fim = str(origem.uf_fim_prestacao or "") if origem else ""
        if uf_inicio and uf_fim:
            # RC SEFAZ/SP 20363/2019 e 17496/2018: considerar local de
            # inicio e fim da PRESTACAO, nao UF do prestador nem da carga.
            esperado_por_trajeto = "1353" if uf_inicio == uf_fim else "2353"
            cfop_conferencia = (
                "COMPATIVEL_COM_TRAJETO (NAO HOMOLOGADO)"
                if analitico.get("CFOP") == esperado_por_trajeto
                else f"DIVERGENCIA_CFOP_TRAJETO: conferir {esperado_por_trajeto}"
            )
        else:
            esperado_por_trajeto = ""
            cfop_conferencia = "UF_INICIO_FIM_PENDENTE"
        municipio_inicio = str(doc.d100.get("COD_MUN_ORIG") or "")
        municipio_fim = str(doc.d100.get("COD_MUN_DEST") or "")
        mesma_cidade = (
            bool(municipio_inicio and municipio_fim)
            and municipio_inicio == municipio_fim
        )
        linhas.extend([
            "=" * 66,
            f"{idx}. CT-e {doc.d100.get('NUM_DOC') or 'SEM NUMERO'} | {doc.chave}",
            f"Emissao: {doc.d100.get('DT_DOC') or 'NAO INFORMADA'} | DT_A_P: {data}",
            f"CFOP candidato D190: {analitico.get('CFOP') or 'REVISAR'}",
            f"UF inicio/fim da prestacao: {uf_inicio or 'NAO IDENTIFICADA'} "
            f"-> {uf_fim or 'NAO IDENTIFICADA'}",
            f"Municipio inicio/fim (IBGE): {municipio_inicio or 'REVISAR'} "
            f"-> {municipio_fim or 'REVISAR'}",
            f"Validacao CFOP x trajeto: {cfop_conferencia}",
            f"CST original do CT-e (XML): {analitico.get('CST_ORIGINAL_XML') or 'NAO IDENTIFICADO'}",
            f"CST candidato estrutural do D190: {analitico.get('CST_EFD_CANDIDATO') or 'NAO IDENTIFICADO'} (NAO HOMOLOGADO)",
            f"Conferencia matematica BC x aliquota x ICMS do XML: {analitico.get('CONFERENCIA_CALCULO_XML') or 'PENDENTE'}",
            "CST para escrituração D190: PENDENTE DE CONFERENCIA",
            f"Valor do frete: R$ {str(doc.d100.get('VL_DOC') or '0').replace('.', ',')}",
            f"Base ICMS informada no XML: R$ {str(analitico.get('BASE_ICMS_XML') or 'NAO INFORMADA').replace('.', ',')}",
            f"Aliquota informada no XML: {analitico.get('ALIQ_ICMS') or 'NAO INFORMADA'}%",
            f"ICMS destacado no XML: R$ {str(doc.icms_destacado_xml).replace('.', ',')}",
            f"Tratamento declarado: {doc.tratamento_credito}",
            f"Triagem: {situacao} | Potencial: {potencial}",
            f"Custeio do frete: {custeio} (comprovacao a verificar)",
            f"NF-e referenciadas no CT-e: {len(nfe_relacionadas)}",
            "Campos de base e credito no D100/D190: NAO HOMOLOGADOS",
        ])
        if mesma_cidade:
            linhas.append(
                "ALERTA: mesmo municipio de inicio e fim; verificar se a "
                "prestacao e intramunicipal e qual tributo incide."
            )
        for chave_nfe in nfe_relacionadas:
            linhas.append(f"  NF-e: {chave_nfe}")
        if not nfe_relacionadas:
            linhas.append("  ALERTA: CT-e sem chave NF-e vinculada.")
        pendencias = t.get("verificacoes_pendentes") or []
        alertas = t.get("impedimentos_ou_alertas") or []
        if pendencias or alertas:
            linhas.append("PENDENCIAS / ALERTAS DA TRIAGEM:")
            linhas.extend(f"  - {v}" for v in [*pendencias, *alertas])
        else:
            linhas.append("Verificar documentalmente custeio, regime, operacao tributada e possiveis vedacoes.")
        linhas.append("")
    linhas.extend([
        "=" * 66,
        "PROXIMAS CONFERENCIAS: extratos de repasse, CT-e, NF-e vinculadas,",
        "tomador efetivo, modalidade de pagamento, tributacao e eventuais estornos.",
        "NENHUM CREDITO APROPRIADO; E110, D100/D190 E PVA DEFINITIVOS BLOQUEADOS.",
    ])
    return "\n".join(linhas)
