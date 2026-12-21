"""Auditoria preventiva dos registros C/D/E da EFD-ICMS/IPI por XML.

Referencia de orientacao: Guia Pratico 3.2.4 (leiaute 020 para 2026).
Distingue campo ausente, valor sob revisao e divergencia comprovavel.
Nao substitui PVA nem infere zero, credito, abatimento ou imposto devido.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from datetime import datetime
from decimal import Decimal, InvalidOperation
import re

from src.sped.gerador_xml_bloco_e import (
    CAMPOS_E110_SAIDA, montar_memoria_e110_rascunho,
)

_CHAVE = re.compile(r"\d{44}")
_CST = re.compile(r"(?:\d{3}|\d{2})")
_CFOP = re.compile(r"\d{4}")
_IGUALDADE = Decimal("0.01")
_REVISAR = ("REVISAR", "NAO_CLASSIFICADO", "PENDENTE", "SEM_CONFIRMACAO")


def _ausente(valor: object) -> bool:
    return (
        valor is None or isinstance(valor, bool)
        or not str(valor).strip()
        or str(valor).strip().upper().startswith(_REVISAR)
    )


def _numero(valor: object) -> Decimal | None:
    if _ausente(valor):
        return None
    try:
        numero = Decimal(str(valor).strip().replace(",", "."))
    except (InvalidOperation, ValueError):
        return None
    if not numero.is_finite() or numero < 0:
        return None
    return numero


def _data_valida(valor: object) -> bool:
    if not isinstance(valor, str) or not re.fullmatch(r"\d{8}", valor):
        return False
    try:
        datetime.strptime(valor, "%d%m%Y")
    except ValueError:
        return False
    return True


def auditar_registros_cde(previa: Mapping[str, object]) -> dict[str, object]:
    """Confere lacunas e cruzamentos sem atribuir imposto ou liberar TXT."""
    if not isinstance(previa, Mapping):
        raise ValueError("Auditoria C/D/E exige previa em formato de objeto")
    cnpj = str(previa.get("cnpj") or "")
    competencia = str(previa.get("competencia") or "")
    if not re.fullmatch(r"\d{14}", cnpj) or not re.fullmatch(r"(0[1-9]|1[0-2])/\d{4}", competencia):
        raise ValueError("CNPJ e competencia invalidos na auditoria C/D/E")

    achados: list[dict[str, str]] = []
    contagem: Counter[str] = Counter()

    def anotar(reg: str, codigo: str, chave: str, campo: str, detalhe: str,
               classificacao: str = "BLOQUEIO") -> None:
        achados.append({
            "registro": reg, "codigo": codigo, "chave": chave, "campo": campo,
            "classificacao": classificacao, "detalhe": detalhe,
        })
        contagem[reg] += 1

    def necessario(dados: Mapping[str, object], campos: tuple[str, ...],
                   reg: str, chave: str) -> None:
        for campo in campos:
            if _ausente(dados.get(campo)):
                anotar(reg, "CAMPO_SEM_CONFIRMACAO", chave, campo,
                       "Campo nao preenchido ou marcado para revisao; nao assumir zero.")

    def monetario(dados: Mapping[str, object], campos: tuple[str, ...],
                  reg: str, chave: str) -> None:
        for campo in campos:
            bruto = dados.get(campo)
            if not _ausente(bruto) and _numero(bruto) is None:
                anotar(reg, "NUMERO_INVALIDO", chave, campo,
                       "Valor negativo, nao numerico ou nao finito.")

    participantes = {
        str(item.get("COD_PART")) for item in previa.get("participantes_0150") or []
        if isinstance(item, Mapping) and not _ausente(item.get("COD_PART"))
    }
    produtos = {
        str(item.get("COD_ITEM")) for item in previa.get("produtos_0200") or []
        if isinstance(item, Mapping) and not _ausente(item.get("COD_ITEM"))
    }
    unidades = {
        str(item.get("UNID")) for item in previa.get("unidades_0190") or []
        if isinstance(item, Mapping) and not _ausente(item.get("UNID"))
    }

    documentos = previa.get("documentos") or []
    transportes = previa.get("transportes_d100") or []
    if not isinstance(documentos, list) or not isinstance(transportes, list):
        raise ValueError("Documentos C100/D100 devem ser listas")

    for doc in documentos:
        if not isinstance(doc, Mapping):
            anotar("C100", "DOCUMENTO_INVALIDO", "", "", "Documento NF-e nao e objeto.")
            continue
        c100 = doc.get("c100") or {}
        if not isinstance(c100, Mapping):
            anotar("C100", "REGISTRO_INVALIDO", "", "", "C100 nao e objeto.")
            continue
        chave = str(c100.get("CHV_NFE") or doc.get("chave") or "")
        campos_minimos = (
            ("IND_OPER", "IND_EMIT", "COD_MOD", "COD_SIT", "SER",
             "NUM_DOC", "CHV_NFE")
            if c100.get("COD_SIT") == "02" else
            ("IND_OPER", "IND_EMIT", "COD_PART", "COD_MOD",
             "COD_SIT", "NUM_DOC", "CHV_NFE", "DT_DOC")
        )
        necessario(c100, campos_minimos, "C100", chave)
        if not _ausente(c100.get("CHV_NFE")) and not _CHAVE.fullmatch(str(c100["CHV_NFE"])):
            anotar("C100", "CHAVE_INVALIDA", chave, "CHV_NFE", "Chave NF-e nao possui 44 digitos.")
        if not _ausente(c100.get("DT_DOC")) and not _data_valida(c100["DT_DOC"]):
            anotar("C100", "DATA_INVALIDA", chave, "DT_DOC", "DT_DOC deve ser data real DDMMAAAA.")
        participante = str(c100.get("COD_PART") or "")
        if participante and participantes and participante not in participantes:
            anotar("C100", "COD_PART_SEM_0150", chave, "COD_PART",
                   "Participante referenciado nao esta cadastrado no 0150.")
        normal = c100.get("COD_SIT") in ("00", "01", "08")
        if normal:
            necessario(c100, ("VL_DOC",), "C100", chave)
            monetario(c100, ("VL_DOC", "VL_MERC", "VL_BC_ICMS",
                             "VL_ICMS", "VL_ICMS_ST"), "C100", chave)
        c190 = doc.get("c190") or []
        c170 = doc.get("c170") or []
        if c100.get("COD_SIT") == "02" and (
            c190 or c170 or doc.get("c101_candidato")
        ):
            anotar("C100", "CANCELADA_COM_FILHOS", chave, "COD_SIT",
                   "NF-e cancelada (02) nao deve gerar C101/C170/C190.")
        if not isinstance(c190, list) or not isinstance(c170, list):
            anotar("C100", "FILHOS_INVALIDOS", chave, "", "C170/C190 devem ser listas.")
            continue
        if normal and not c190:
            anotar("C190", "C190_AUSENTE", chave, "", "Documento NF-e normal sem analitico C190.")
        # Entrada de terceiros: C170 em regra exigido, sujeito a excecoes
        # da legislacao e do perfil. Nao tratar saida propria como falta.
        if normal and c100.get("IND_OPER") == "0" and c100.get("IND_EMIT") == "1" and not c170:
            anotar("C170", "ITENS_ENTRADA_CONFERIR", chave, "",
                   "NF-e de entrada de terceiros sem C170; verificar excecoes do Guia.",
                   "REVISAO")
        numeros_item: set[str] = set()
        for item in c170:
            if not isinstance(item, Mapping):
                anotar("C170", "ITEM_INVALIDO", chave, "", "C170 nao e objeto.")
                continue
            necessario(item, ("NUM_ITEM", "COD_ITEM", "QTD", "UNID", "VL_ITEM",
                              "CST_ICMS", "CFOP"), "C170", chave)
            num = str(item.get("NUM_ITEM") or "")
            if num:
                if num in numeros_item:
                    anotar("C170", "NUM_ITEM_DUPLICADO", chave, "NUM_ITEM",
                           "Numero de item repetido no mesmo documento.")
                numeros_item.add(num)
            codigo = str(item.get("COD_ITEM") or "")
            if codigo and produtos and codigo not in produtos:
                anotar("C170", "COD_ITEM_SEM_0200", chave, "COD_ITEM",
                       "Produto referenciado nao existe no cadastro 0200.")
            unid = str(item.get("UNID") or "")
            if unid and unidades and unid not in unidades:
                anotar("C170", "UNID_SEM_0190", chave, "UNID",
                       "Unidade referenciada nao existe no registro 0190.")
            cfop = str(item.get("CFOP") or "")
            if cfop and not _CFOP.fullmatch(cfop):
                anotar("C170", "CFOP_INVALIDO", chave, "CFOP", "CFOP deve ter quatro digitos.")
            monetario(item, ("VL_ITEM", "VL_ICMS", "VL_BC_ICMS"), "C170", chave)
        impostos_c190: list[Decimal] = []
        grupo_c190: set[tuple[str, str, str]] = set()
        for grupo in c190:
            if not isinstance(grupo, Mapping):
                anotar("C190", "ANALITICO_INVALIDO", chave, "", "C190 nao e objeto.")
                continue
            necessario(grupo, ("CST_ICMS", "CFOP", "ALIQ_ICMS", "VL_OPR",
                               "VL_BC_ICMS", "VL_ICMS", "VL_RED_BC"), "C190", chave)
            monetario(grupo, ("VL_OPR", "VL_BC_ICMS", "VL_ICMS", "VL_RED_BC"), "C190", chave)
            cfop = str(grupo.get("CFOP") or "")
            if cfop and not _CFOP.fullmatch(cfop):
                anotar("C190", "CFOP_INVALIDO", chave, "CFOP", "CFOP deve ter quatro digitos.")
            chave_grupo = tuple(str(grupo.get(n) or "") for n in ("CST_ICMS", "CFOP", "ALIQ_ICMS"))
            if all(chave_grupo):
                if chave_grupo in grupo_c190:
                    anotar("C190", "GRUPO_DUPLICADO", chave, "",
                           "Mesmo CST/CFOP/aliquota repetido no documento.")
                grupo_c190.add(chave_grupo)
            vl = _numero(grupo.get("VL_ICMS"))
            if vl is not None:
                impostos_c190.append(vl)
        total = _numero(c100.get("VL_ICMS"))
        if total is not None and len(impostos_c190) == len(c190) and c190:
            if abs(total - sum(impostos_c190)) > _IGUALDADE:
                anotar("C100/C190", "ICMS_ANALITICO_DIVERGENTE", chave, "VL_ICMS",
                       "ICMS do documento diverge do somatorio dos analiticos C190.")

    for doc in transportes:
        if not isinstance(doc, Mapping):
            anotar("D100", "DOCUMENTO_INVALIDO", "", "", "CT-e nao e objeto.")
            continue
        d100 = doc.get("d100") or {}
        if not isinstance(d100, Mapping):
            anotar("D100", "REGISTRO_INVALIDO", "", "", "D100 nao e objeto.")
            continue
        chave = str(d100.get("CHV_CTE") or doc.get("chave") or "")
        cancelado = d100.get("COD_SIT") in {"02", "03"}
        campos_identificacao = (
            ("IND_OPER", "IND_EMIT", "COD_MOD", "COD_SIT", "SER", "NUM_DOC", "CHV_CTE")
            if cancelado else
            ("IND_OPER", "IND_EMIT", "COD_PART", "COD_MOD", "COD_SIT", "NUM_DOC",
             "CHV_CTE", "DT_DOC", "TP_CTE", "COD_MUN_ORIG", "COD_MUN_DEST")
        )
        necessario(d100, campos_identificacao, "D100", chave)
        if not _ausente(d100.get("CHV_CTE")) and not _CHAVE.fullmatch(str(d100["CHV_CTE"])):
            anotar("D100", "CHAVE_INVALIDA", chave, "CHV_CTE", "Chave CT-e nao possui 44 digitos.")
        if cancelado:
            permitidos = set(campos_identificacao) | {"REG", "SUB"}
            for campo, valor in d100.items():
                if campo not in permitidos and valor not in (None, ""):
                    anotar("D100", "CANCELADO_COM_CAMPO_INFORMADO", chave, campo,
                           "D100 cancelado exige campos nao identificadores vazios.")
            if doc.get("d190") != []:
                anotar("D100", "CANCELADO_COM_FILHOS", chave, "COD_SIT",
                       "CT-e cancelado nao deve gerar D190.")
            continue
        if not _ausente(d100.get("DT_DOC")) and not _data_valida(d100["DT_DOC"]):
            anotar("D100", "DATA_INVALIDA", chave, "DT_DOC", "DT_DOC deve ser data real DDMMAAAA.")
        participante = str(d100.get("COD_PART") or "")
        if participante and participantes and participante not in participantes:
            anotar("D100", "COD_PART_SEM_0150", chave, "COD_PART",
                   "Prestador referenciado nao esta cadastrado no 0150.")
        d190 = doc.get("d190") or []
        if not isinstance(d190, list):
            anotar("D190", "ANALITICOS_INVALIDOS", chave, "", "D190 nao e lista.")
            continue
        if d100.get("COD_SIT") in ("00", "01", "08") and not d190:
            anotar("D190", "D190_AUSENTE", chave, "",
                   "CT-e normal sem analiticos; conferir exigencia conforme perfil.")
        # Guia Pratico, D100: em entrada sem direito a credito, base, ICMS
        # e aliquota de credito nao devem ser informados. O status SEM_CREDITO
        # nao confirma CST/CFOP nem a prova fiscal da falta de direito.
        sem_credito_declarado = (
            d100.get("IND_OPER") == "0"
            and doc.get("tratamento_credito") == "SEM_CREDITO"
        )
        for grupo in d190:
            if not isinstance(grupo, Mapping):
                anotar("D190", "ANALITICO_INVALIDO", chave, "", "D190 nao e objeto.")
                continue
            campos_requeridos = (
                ("CST_ICMS", "CFOP", "VL_OPR") if sem_credito_declarado
                else ("CST_ICMS", "CFOP", "ALIQ_ICMS", "VL_OPR", "VL_BC_ICMS", "VL_ICMS")
            )
            necessario(grupo, campos_requeridos, "D190", chave)
            if sem_credito_declarado:
                for campo in ("ALIQ_ICMS", "VL_BC_ICMS", "VL_ICMS"):
                    # Somente o literal vazio e aceito: REVISAR, zero ou
                    # ICMS do XML copiado nao constituem decisao fiscal.
                    if grupo.get(campo) is not None and str(grupo[campo]).strip():
                        anotar(
                            "D190", "SEM_CREDITO_CAMPO_INFORMADO", chave, campo,
                            "CT-e declarado sem credito: campo deve ficar vazio, "
                            "nao copiar ICMS/base/aliquota do XML.",
                        )
            # O campo de reducao da base do D190 depende do CST da
            # escrituracao. Apenas CST 020/070 permite afirmar, por esta
            # regra, exigencia da reducao; CST sob revisao exige analise
            # e nao bloqueio adicional assumindo reducao de base.
            cst = str(grupo.get("CST_ICMS") or "").strip()
            reducao = grupo.get("VL_RED_BC")
            if _ausente(reducao):
                if cst in {"020", "070", "20", "70"}:
                    anotar("D190", "REDUCAO_BC_PENDENTE", chave, "VL_RED_BC",
                           "CST com reducao exige conferir valor da reducao de BC.")
                elif _ausente(cst):
                    anotar("D190", "REDUCAO_BC_CONDICIONAL", chave, "VL_RED_BC",
                           "Revisar o campo apos definir CST do tomador; "
                           "nao assumir reducao ou zero.", "REVISAO")
                else:
                    anotar("D190", "REDUCAO_BC_CONFERIR", chave, "VL_RED_BC",
                           "Conferir preenchimento do campo com o leiaute e CST.",
                           "REVISAO")
            monetario(grupo, ("VL_OPR", "VL_BC_ICMS", "VL_ICMS", "VL_RED_BC"), "D190", chave)
            cfop = str(grupo.get("CFOP") or "")
            if cfop and not _CFOP.fullmatch(cfop):
                anotar("D190", "CFOP_INVALIDO", chave, "CFOP", "CFOP deve ter quatro digitos.")
        monetario(d100, ("VL_DOC", "VL_SERV", "VL_BC_ICMS", "VL_ICMS"), "D100", chave)
        if sem_credito_declarado:
            for campo in ("VL_BC_ICMS", "VL_ICMS"):
                if d100.get(campo) is not None and str(d100[campo]).strip():
                    anotar(
                        "D100", "SEM_CREDITO_CAMPO_INFORMADO", chave, campo,
                        "CT-e sem credito declarado: manter vazio no D100 "
                        "e preservar o ICMS destacado apenas para conferencia.",
                    )
        # No CT-e que possui um unico D190, a base e o ICMS escriturados
        # devem conferir com os respectivos campos do D100 pai. Nao basta
        # preencher o analitico e deixar o documento pai em revisao.
        # Multiplos analiticos exigem conciliacao especifica por agrupamento;
        # esta validacao nao presume distribuicao ou credito nesses casos.
        if len(d190) == 1 and isinstance(d190[0], Mapping):
            unico = d190[0]
            for campo in ("VL_BC_ICMS", "VL_ICMS"):
                filho = _numero(unico.get(campo))
                pai = _numero(d100.get(campo))
                if filho is None:
                    continue  # Campo filho ja apontado pelo validador D190.
                if pai is None:
                    anotar(
                        "D100/D190", "VALOR_PAI_NAO_CONFERIDO", chave, campo,
                        f"{campo} do D190 documentado, mas D100 pai permanece "
                        "sem confirmacao. Conferir ambos, sem copiar do XML "
                        "ou presumir credito.",
                    )
                elif abs(pai - filho) > _IGUALDADE:
                    anotar(
                        "D100/D190", "VALOR_PAI_FILHO_DIVERGENTE", chave, campo,
                        f"{campo} do D100 e D190 divergem. Revisar apuracao "
                        "e referencias antes de exportar TXT.",
                    )

    memoria = montar_memoria_e110_rascunho(
        confirmacoes=previa.get("confirmacoes_apuracao"),
        memoria_documental=previa.get("memoria_pre_apuracao_e110"),
        cnpj=cnpj, competencia=competencia,
    )
    e110 = memoria["registro_e110_candidato"]
    necessario(e110, tuple(CAMPOS_E110_SAIDA), "E110", "")
    monetario(e110, tuple(CAMPOS_E110_SAIDA), "E110", "")
    for campo, valor in e110.items():
        if (
            not _ausente(valor)
            and campo not in memoria["campos_documentados"]
            and campo not in memoria["campos_derivados"]
            and campo != "VL_SLD_CREDOR_ANT"
        ):
            anotar("E110", "CAMPO_SEM_EVIDENCIA", "", campo,
                   "Valor declarado sem referencia fiscal individual.",
                   "REVISAO")

    return {
        "tipo": "AUDITORIA_PRE_PVA_CDE",
        "cnpj": cnpj, "competencia": competencia,
        "achados": achados,
        "total_achados": len(achados),
        "bloqueios": sum(1 for x in achados if x["classificacao"] == "BLOQUEIO"),
        "para_revisar": sum(1 for x in achados if x["classificacao"] == "REVISAO"),
        "por_registro": dict(sorted(contagem.items())),
        "apto_pva": False,
        "apto_transmitir": False,
    }


def formatar_auditoria_cde(relatorio: Mapping[str, object]) -> str:
    """Painel rastreavel com as chaves e campos; nao diz que houve PVA."""
    linhas = [
        "AUDITORIA C/D/E - NAO HOMOLOGADA / NAO TRANSMITIR",
        f"CNPJ {relatorio['cnpj']} | {relatorio['competencia']}",
        f"Bloqueios: {relatorio['bloqueios']} | Revisoes: {relatorio['para_revisar']}",
        "REGISTROS: " + (
            ", ".join(f"{reg}={total}" for reg, total in relatorio["por_registro"].items())
            or "nenhum"
        ),
        "",
    ]
    for item in relatorio["achados"]:
        linhas.append(
            f"- [{item['classificacao']}] {item['registro']}.{item['campo'] or 'GERAL'} "
            f"{item['codigo']} | {item['chave'] or 'SEM CHAVE'}: {item['detalhe']}"
        )
    if not relatorio["achados"]:
        linhas.append("Sem achados nesta auditoria parcial; nao equivale a validacao do PVA.")
    linhas.append("Rever documentos, regras fiscais e apuracoes no PVA antes de transmitir.")
    return "\n".join(linhas)

