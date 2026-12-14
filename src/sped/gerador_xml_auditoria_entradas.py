"""Auditoria de ICMS das NF-e de entrada, por CFOP/CST e documento.

Compara C100/C190/C170 com ICMS declarado no XML original, quando acessivel.
Nenhum valor observado concede direito ao credito de ICMS. XML de transferencias,
retornos e operacoes especiais exige analise fiscal individualizada por natureza,
mesmo quando o XML registra imposto igual a zero.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from xml.etree import ElementTree as ET

from src.sped.gerador_xml_txt_rascunho import _dados

CENTAVO = Decimal("0.01")


def _moeda(valor: object, campo: str) -> Decimal:
    if isinstance(valor, bool) or valor is None or not str(valor).strip():
        raise ValueError(f"{campo}: nao informado")
    try:
        numero = Decimal(str(valor).strip().replace(",", "."))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"{campo}: valor nao numerico") from exc
    if not numero.is_finite() or numero < 0 or numero != numero.quantize(CENTAVO):
        raise ValueError(f"{campo}: valor invalido")
    return numero


def _valor_xml(origem: str) -> Decimal:
    """Relê o vICMS da NF-e original (inclusive dentro de ZIP)."""
    from src.sped.gerador_xml_previa import _origem_bytes
    from src.sped.gerador_xml_inventario import _sem_namespace
    raiz = _sem_namespace(ET.fromstring(_origem_bytes(origem)))
    inf = raiz.find(".//infNFe")
    if inf is None:
        raise ValueError("infNFe nao encontrada")
    total = inf.find("total/ICMSTot/vICMS")
    if total is None or total.text is None:
        raise ValueError("ICMSTot/vICMS ausente no XML original")
    return _moeda(total.text, "XML.ICMSTot.vICMS")


def auditar_icms_entradas(
    previa: object, *, verificar_xml_origem: bool = True,
) -> dict[str, object]:
    """Audita todas as entradas de um lote sem modificar o preview."""
    dados = _dados(previa)
    documentos = dados.get("documentos") or []
    if not isinstance(documentos, list):
        raise ValueError("Documentos da previa devem ser lista")
    grupos: dict[str, dict[str, object]] = defaultdict(lambda: {
        "chaves": set(), "csts": set(), "registros_c190": 0,
        "valor_operacoes": Decimal("0.00"), "icms": Decimal("0.00"),
    })
    csts: dict[str, dict[str, object]] = defaultdict(lambda: {
        "chaves": set(), "cfops": set(), "icms": Decimal("0.00"),
    })
    relacao: list[dict[str, object]] = []
    contador = {"nfe_entrada": 0, "com_icms_c100": 0, "sem_icms_c100": 0,
                "xml_conferidos": 0, "xml_indisponiveis": 0,
                "com_inconsistencias": 0, "retorno_simbolico_documentado": 0,
                "c190_sem_valor_legivel": 0}
    icms_c100 = Decimal("0.00")
    icms_c190 = Decimal("0.00")
    icms_c170 = Decimal("0.00")
    problemas: list[dict[str, str]] = []
    chaves: set[str] = set()
    for doc in documentos:
        if not isinstance(doc, Mapping):
            problemas.append({"chave": "", "codigo": "DOCUMENTO_INVALIDO",
                             "detalhe": "Documento nao e objeto"})
            continue
        c100 = doc.get("c100") or {}
        if not isinstance(c100, Mapping):
            problemas.append({"chave": "", "codigo": "C100_INVALIDO",
                             "detalhe": "C100 da previa nao e objeto"})
            continue
        if c100.get("IND_OPER") != "0" or c100.get("COD_SIT") == "02":
            # Entrada propria cancelada: manter C100 para EFD, mas
            # nao auditar como entrada com operacao ou credito valido.
            continue
        contador["nfe_entrada"] += 1
        chave = str(doc.get("chave") or c100.get("CHV_NFE") or "")
        numero = str(c100.get("NUM_DOC") or "")
        achados: list[str] = []
        if not chave or chave in chaves:
            achados.append("CHAVE_DUPLICADA_OU_AUSENTE")
        chaves.add(chave)
        if str(c100.get("COD_SIT") or "") != "00":
            achados.append("SITUACAO_NF_A_CONFERIR")
        try:
            vl_c100 = _moeda(c100.get("VL_ICMS"), "C100.VL_ICMS")
            icms_c100 += vl_c100
            if vl_c100 > 0:
                contador["com_icms_c100"] += 1
            else:
                contador["sem_icms_c100"] += 1
        except ValueError:
            vl_c100 = None
            achados.append("C100_ICMS_INVALIDO")
        cfops_doc: set[str] = set()
        csts_doc: set[str] = set()
        vl_c190 = Decimal("0.00")
        vl_c170 = Decimal("0.00")
        ok_c190 = True
        grupos_documento = doc.get("c190") or []
        if not isinstance(grupos_documento, list) or not grupos_documento:
            achados.append("C190_AUSENTE")
            ok_c190 = False
        else:
            for grupo in grupos_documento:
                if not isinstance(grupo, Mapping):
                    ok_c190 = False
                    achados.append("C190_INVALIDO")
                    continue
                cfop = str(grupo.get("CFOP") or "").strip()
                cst = str(grupo.get("CST_ICMS") or "").strip()
                if len(cfop) != 4 or not cfop.isdecimal() or len(cst) not in (2, 3) or not cst.isdecimal():
                    ok_c190 = False
                    achados.append("CFOP_CST_NAO_CONFERIDOS")
                    continue
                try:
                    valor = _moeda(grupo.get("VL_ICMS"), "C190.VL_ICMS")
                    operacao = _moeda(grupo.get("VL_OPR"), "C190.VL_OPR")
                except ValueError:
                    ok_c190 = False
                    achados.append("C190_VALOR_INVALIDO")
                    contador["c190_sem_valor_legivel"] += 1
                    continue
                cfops_doc.add(cfop)
                csts_doc.add(cst)
                vl_c190 += valor
                key = grupos[cfop]
                key["chaves"].add(chave)
                key["csts"].add(cst)
                key["registros_c190"] += 1
                key["icms"] += valor
                key["valor_operacoes"] += operacao
                ck = csts[cst]
                ck["chaves"].add(chave)
                ck["cfops"].add(cfop)
                ck["icms"] += valor
            if ok_c190:
                icms_c190 += vl_c190
        if vl_c100 is not None and ok_c190 and vl_c100 != vl_c190:
            achados.append("C100_C190_DIVERGENTES")
        itens = doc.get("c170") or []
        ok_c170 = bool(itens) and isinstance(itens, list)
        if ok_c170:
            for item in itens:
                if not isinstance(item, Mapping):
                    ok_c170 = False
                    achados.append("C170_INVALIDO")
                    break
                try:
                    vl_c170 += _moeda(item.get("VL_ICMS"), "C170.VL_ICMS")
                except ValueError:
                    ok_c170 = False
                    achados.append("C170_ICMS_INVALIDO")
                    break
            if ok_c170:
                icms_c170 += vl_c170
                if ok_c190 and vl_c190 != vl_c170:
                    achados.append("C170_C190_DIVERGENTES")
        simbolico = any("RETORNO_SIMBOLICO_2907" in str(x)
                       for x in (doc.get("alertas") or []))
        if simbolico:
            contador["retorno_simbolico_documentado"] += 1
        xml_situacao = "SEM_FONTE"
        origem = str(doc.get("origem") or "")
        if verificar_xml_origem and origem:
            try:
                vl_xml = _valor_xml(origem)
                contador["xml_conferidos"] += 1
                xml_situacao = "CONFERIDO"
                if vl_c100 is not None and vl_c100 != vl_xml:
                    achados.append("C100_XML_DIVERGENTES")
                if ok_c190 and vl_c190 != vl_xml:
                    achados.append("C190_XML_DIVERGENTES")
            except (OSError, ValueError, ET.ParseError, KeyError):
                contador["xml_indisponiveis"] += 1
                xml_situacao = "ORIGEM_INDISPONIVEL"
        situacao = ("INCONSISTENCIA_DOCUMENTAL" if achados
                    else "ICMS_DESTACADO_REVISAR_DIREITO_CREDITO"
                    if vl_c100 is not None and vl_c100 > 0
                    else "ICMS_NAO_DESTACADO_REVISAR_NATUREZA")
        if achados:
            contador["com_inconsistencias"] += 1
            problemas.extend(
                {"chave": chave, "codigo": achado, "detalhe": "Conferir XML/C100/C170/C190"}
                for achado in sorted(set(achados))
            )
        relacao.append({
            "chave": chave, "numero": numero,
            "emissao_propria": c100.get("IND_EMIT") == "0",
            "cfops": sorted(cfops_doc), "csts": sorted(csts_doc),
            "icms_c100": f"{vl_c100:.2f}" if vl_c100 is not None else None,
            "icms_c190": f"{vl_c190:.2f}" if ok_c190 else None,
            "icms_c170": f"{vl_c170:.2f}" if ok_c170 else None,
            "xml_origem": xml_situacao,
            "retorno_simbolico_sinalizado": simbolico,
            "situacao": situacao, "achados": sorted(set(achados)),
        })
    cfops = {
        codigo: {
            "nfes": len(v["chaves"]), "csts": sorted(v["csts"]),
            "registros_c190": v["registros_c190"],
            "vl_operacoes_c190": f"{v['valor_operacoes']:.2f}",
            "icms_c190": f"{v['icms']:.2f}",
        }
        for codigo, v in sorted(grupos.items())
    }
    por_cst = {
        codigo: {
            "nfes": len(v["chaves"]), "cfops": sorted(v["cfops"]),
            "icms_c190": f"{v['icms']:.2f}",
        }
        for codigo, v in sorted(csts.items())
    }
    observacoes = [
        "Soma do ICMS da NF-e nao equivale a credito fiscal permitido.",
        "CFOP 1949, 2907 e 2949, quando presentes, exigem revisao da natureza e da contraparte; nao presumir compra ou credito.",
        "Transferencia, retorno simbolico, remessa e devolucao devem ter tratamento fiscal conforme documentos e regras aplicaveis.",
    ]
    if contador["nfe_entrada"] and contador["com_icms_c100"] == 0:
        observacoes.append(
            "Todos os C100 das entradas mostram ICMS zero: verificar XML original, finalidade, documentos vinculados e eventual credito de transferencia."
        )
    if contador["xml_indisponiveis"]:
        observacoes.append(
            f"{contador['xml_indisponiveis']} XMLs de origem nao puderam ser relidos; "
            "nao considerar a comparacao independente concluida."
        )
    return {
        "tipo": "AUDITORIA_ENTRADAS_ICMS_NAO_HOMOLOGADA",
        "cnpj": str(dados.get("cnpj") or ""),
        "competencia": str(dados.get("competencia") or ""),
        "uf": str(dados.get("uf") or ""),
        "contagem": contador,
        "icms_c100_total_observado": f"{icms_c100:.2f}",
        "icms_c190_total_legivel": f"{icms_c190:.2f}",
        "icms_c170_total_legivel": f"{icms_c170:.2f}",
        "por_cfop": cfops, "por_cst": por_cst,
        "documentos": relacao, "achados": problemas,
        "observacoes": observacoes,
        "credito_apropriado": None, "apto_transmitir": False,
    }


def formatar_auditoria_entradas(resultado: Mapping[str, object]) -> str:
    contador = resultado["contagem"]
    linhas = [
        "FISCALPRO - AUDITORIA DE ENTRADAS ICMS (SOMENTE LEITURA)",
        f"CNPJ {resultado['cnpj']} | {resultado['competencia']} | UF {resultado['uf']}",
        "NF-e de entrada: " + str(contador["nfe_entrada"]),
        "ICMS C100 observado: R$ " + str(resultado["icms_c100_total_observado"]),
        "ICMS C190 legivel: R$ " + str(resultado["icms_c190_total_legivel"]),
        "XML original conferido: " + str(contador["xml_conferidos"]),
        "XML original indisponivel: " + str(contador["xml_indisponiveis"]),
        "Documentos com inconsistencias: " + str(contador["com_inconsistencias"]),
        "Retornos simbolicos 2907 identificados: " + str(contador["retorno_simbolico_documentado"]),
        "",
        "POR CFOP - NF-e com esse CFOP (uma NF-e pode conter varios):",
    ]
    for cfop, info in resultado["por_cfop"].items():
        linhas.append(
            f"- {cfop}: {info['nfes']} NF-e; {info['registros_c190']} C190; "
            f"CST {', '.join(info['csts'])}; ICMS R$ {info['icms_c190']}; "
            f"valor operacoes R$ {info['vl_operacoes_c190']}"
        )
    linhas.extend(("", "POR CST:"))
    for cst, info in resultado["por_cst"].items():
        linhas.append(
            f"- {cst}: {info['nfes']} NF-e; CFOP {', '.join(info['cfops'])}; "
            f"ICMS R$ {info['icms_c190']}"
        )
    linhas.extend(("", "ACHADOS DOCUMENTAIS:"))
    if resultado["achados"]:
        for item in resultado["achados"][:100]:
            linhas.append(
                f"- {item['codigo']} | {item['chave']}: {item['detalhe']}"
            )
        if len(resultado["achados"]) > 100:
            linhas.append(f"... e mais {len(resultado['achados'])-100} achados.")
    else:
        linhas.append("- Nenhuma divergencia interna detectada nas notas analisadas.")
    linhas.extend(("", "DOCUMENTOS - CONFERENCIA INDIVIDUAL APENAS DOS CASOS NECESSARIOS:"))
    for doc in resultado["documentos"]:
        if doc["achados"] or doc["situacao"] == "ICMS_DESTACADO_REVISAR_DIREITO_CREDITO":
            linhas.append(
                f"- NF-e {doc['numero']} | {doc['chave']} | "
                f"CFOP {','.join(doc['cfops'])}; CST {','.join(doc['csts'])}; "
                f"ICMS C100 {doc['icms_c100']}; situacao {doc['situacao']}"
            )
    linhas.extend(("", "ORIENTACOES:"))
    linhas.extend("- " + texto for texto in resultado["observacoes"])
    linhas.extend((
        "", "Nenhum credito foi apropriado. Nao assinar nem transmitir."
    ))
    return "\n".join(linhas)
