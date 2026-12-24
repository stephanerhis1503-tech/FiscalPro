"""Concilia envio Mercado Livre de NF-e com CT-e, somente leitura.

Nao presume credito ICMS; numero de envio precisa estar explicitamente
identificado nas informacoes adicionais da NF-e. SKU/valor/data nao vinculam.
"""
from __future__ import annotations
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Mapping
import re
import xml.etree.ElementTree as ET
from openpyxl import load_workbook

_PADRAO_ENVIO = re.compile(r"(?i)\bSALE-sale-(\d{9,14})\b")
_PADRAO_NOMEADO = re.compile(
    r"(?i)\b(?:shipment[_ -]?id|shipping[_ -]?id|id\s*(?:do\s*)?envio|"
    r"n[úu]mero\s*(?:do\s*)?envio)\s*[:=]\s*(\d{9,14})\b"
)
_COLS = ("Número do envio", "Envio pago pelo vendedor",
         "Tipo de operação", "Status da operação", "SKU",
         "Número da operação", "Data da venda")


def extrair_ids_envio_nfe(inf_nfe: ET.Element | None) -> list[str]:
    """Apenas ID explicitamente reconhecido; nunca inferir de outro numero."""
    if inf_nfe is None:
        return []
    grupo = inf_nfe.find("infAdic")
    if grupo is None:
        return []
    texto = " ".join(x for x in grupo.itertext() if x)
    return sorted(set(m.group(1) for p in (_PADRAO_ENVIO, _PADRAO_NOMEADO)
                      for m in p.finditer(texto)))


def _valor(valor: object) -> Decimal:
    if valor is None or str(valor).strip() == "":
        return Decimal("0")
    s = str(valor).strip().replace("R$", "").strip()
    if re.fullmatch(r"-?\d{1,3}(?:\.\d{3})+,\d{1,2}", s):
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d+,\d{1,2}", s):
        s = s.replace(",", ".")
    try:
        d = Decimal(s)
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError("Valor financeiro invalido na conciliacao") from exc
    if not d.is_finite() or d != d.quantize(Decimal(".01")):
        raise ValueError("Valor de frete ML invalido")
    return d


def ler_envios_conciliacao_ml(arquivo: str | Path) -> dict:
    p = Path(arquivo)
    if p.suffix.lower() != ".xlsx" or not p.is_file():
        raise ValueError("Selecione o Excel de conciliacao por vendas")
    if p.stat().st_size > 25 * 1024 * 1024:
        raise ValueError("Relatorio de conciliacao acima de 25MB")
    wb = load_workbook(p, read_only=True, data_only=True)
    try:
        ws = wb["DAILY_CONCILIATION"] if "DAILY_CONCILIATION" in wb else wb.active
        ws.reset_dimensions()
        cabecalho = None
        envios: dict[str, dict] = {}
        for num_linha, linha in enumerate(ws.iter_rows(values_only=True), 1):
            if cabecalho is None:
                mapa = {str(v).strip(): i for i, v in enumerate(linha) if isinstance(v, str)}
                if all(k in mapa for k in _COLS):
                    cabecalho = mapa
                continue
            def campo(nome: str):
                pos = cabecalho[nome]
                return linha[pos] if pos < len(linha) else None
            if str(campo("Tipo de operação") or "").strip().lower() != "venda":
                continue
            if str(campo("Status da operação") or "").strip().lower() != "pago":
                continue
            envio = str(campo("Número do envio") or "").strip()
            if envio.endswith(".0"):
                envio = envio[:-2]
            if not re.fullmatch(r"\d{9,14}", envio):
                continue
            valor = _valor(campo("Envio pago pelo vendedor"))
            r = envios.setdefault(envio, {
                "numero_envio": envio, "valor_frete": Decimal("0"),
                "skus": set(), "operacoes": set(), "datas": set(),
                "descricoes": set(), "periodos_faturamento": set(),
                "linhas": [], "qtd_cobrancas": 0,
            })
            r["valor_frete"] += valor
            if valor != 0:
                r["qtd_cobrancas"] += 1
            for col, destino in (("SKU", "skus"), ("Número da operação", "operacoes"),
                                  ("Data da venda", "datas"), ("Item", "descricoes"),
                                  ("Período de faturamento", "periodos_faturamento")):
                dado = str(campo(col) or "").strip() if col in cabecalho else ""
                if dado: r[destino].add(dado)
            r["linhas"].append(num_linha)
        if cabecalho is None:
            raise ValueError("Colunas de conciliacao ML nao encontradas")
    finally:
        wb.close()
    saida = {}
    for envio, r in sorted(envios.items()):
        saida[envio] = {
            "numero_envio": envio,
            "frete_vendedor": str(r["valor_frete"].quantize(Decimal(".01"))),
            "skus": sorted(r["skus"]), "operacoes": sorted(r["operacoes"]),
            "datas": sorted(r["datas"]), "linhas": r["linhas"],
            "descricoes": sorted(r["descricoes"]),
            "periodos_faturamento": sorted(r["periodos_faturamento"]),
            "qtd_cobrancas": r["qtd_cobrancas"],
        }
    return {
        "arquivo": p.name, "cnpj_titular_planilha": None, "envios": saida,
        "qtd_envios_cobrados": sum(Decimal(d["frete_vendedor"]) > 0 for d in saida.values()),
        "total_frete_cobrado": str(sum((Decimal(d["frete_vendedor"]) for d in saida.values()),
                                      Decimal("0")).quantize(Decimal(".01"))),
    }



def resumir_cobertura_vendas_full(preview, relatorio: Mapping[str, object]) -> dict:
    """Compara vendas pagas do ML com NF-e do lote por ID de envio explicito.

    Relatorio financeiro nao comprova sozinho faturamento fiscal completo:
    pode conter contas/CNPJs diferentes, ajuste em periodo posterior,
    cancelamentos, trocas e multiplas notas para uma venda.
    """
    envios = relatorio.get("envios")
    if not isinstance(envios, Mapping):
        raise ValueError("Relatorio ML sem envios para conferencia do Full")
    nfes = [
        doc for doc in preview.documentos
        if doc.c100.get("IND_OPER") == "1" and doc.c100.get("COD_MOD") == "55"
        and doc.c100.get("COD_SIT") != "02"
    ]
    vinculados: dict[str, set[str]] = defaultdict(set)
    nfes_sem_id: list[str] = []
    nfes_varios_ids: list[str] = []
    nfes_ids_fora_relatorio: list[str] = []
    for nota in nfes:
        ids = sorted(set(getattr(nota, "ids_envio_ml", []) or []))
        if not ids:
            nfes_sem_id.append(str(nota.chave))
        if len(ids) > 1:
            nfes_varios_ids.append(str(nota.chave))
        if ids and any(x not in envios for x in ids):
            nfes_ids_fora_relatorio.append(str(nota.chave))
        for envio in ids:
            if envio in envios:
                vinculados[envio].add(str(nota.chave))
    sem_vinculo = sorted(set(envios) - set(vinculados))
    duplicidades = sorted(x for x, chaves in vinculados.items() if len(chaves) > 1)
    return {
        "tipo": "COBERTURA_VENDAS_ML_FULL_POR_ID_NAO_HOMOLOGADA",
        "nfes_saida_xml": len(nfes),
        "envios_pagos_relatorio": len(envios),
        "envios_com_nfe_vinculada": len(vinculados),
        "envios_sem_nfe_vinculada_no_lote": len(sem_vinculo),
        "ids_envios_sem_nfe_vinculada": sem_vinculo,
        "nfes_sem_id_envio": len(nfes_sem_id),
        "nfes_com_varios_ids_envio": len(nfes_varios_ids),
        "nfes_com_id_fora_do_relatorio": len(nfes_ids_fora_relatorio),
        "envios_vinculados_multiplas_nfes": len(duplicidades),
        "cnpj_conta_ml_confirmado": False,
        "cobertura_fiscal_completa_confirmada": False,
        "observacoes": [
            "Envio pago do ML nao equivale necessariamente a uma NF-e.",
            "A conta/CNPJ do ML e o periodo fiscal precisam de confirmacao.",
            "Envio sem NF-e vinculada neste lote NAO prova nota nao emitida.",
            "Conciliar operacoes, NFe, cancelamentos, devolucoes e Full antes do E110.",
        ],
        "apto_transmitir": False,
    }


def conciliar_fretes_ml(previa, arquivo: str | Path) -> dict:
    """Triagem por ID de envio, sem classificar credito fiscal."""
    relatorio = ler_envios_conciliacao_ml(arquivo)
    cobertura_full = resumir_cobertura_vendas_full(previa, relatorio)
    envios = relatorio["envios"]
    saidas = [d for d in previa.documentos if d.c100.get("IND_OPER") == "1"]
    repetidos: dict[str, set[str]] = defaultdict(set)
    for d in saidas:
        for envio in getattr(d, "ids_envio_ml", []):
            repetidos[envio].add(d.chave)
    nfes = {}
    for d in saidas:
        ids = sorted(set(getattr(d, "ids_envio_ml", [])))
        id_envio = ids[0] if len(ids) == 1 else None
        ml = envios.get(id_envio) if id_envio else None
        status = "ID_ENVIO_AUSENTE_NO_XML" if not ids else "MULTIPLOS_IDS_ENVIO"
        if id_envio:
            status = "ENVIO_COMPARTILHADO_REVISAR" if len(repetidos[id_envio]) > 1 else "ENVIO_NAO_LOCALIZADO"
            if len(repetidos[id_envio]) == 1 and ml:
                status = "ENVIO_LOCALIZADO_SEM_COBRANCA"
                if Decimal(ml["frete_vendedor"]) > 0:
                    status = "COBRANCA_LOCALIZADA_SEM_HOMOLOGACAO"
                    sku_xml = set(getattr(d, "codigos_itens_xml", []))
                    if sku_xml and not sku_xml.intersection(ml["skus"]):
                        status = "SKU_DIVERGENTE_REVISAR"
        if d.c100.get("COD_SIT") == "02":
            status = "NFE_CANCELADA_SEFAZ_REVISAR_FRETE"
        nfes[d.chave] = {
            "chave": d.chave, "numero": d.c100.get("NUM_DOC", ""),
            "envio": id_envio, "frete_ml": ml["frete_vendedor"] if ml else None,
            "status": status,
            "sku_xml": sorted(set(getattr(d, "codigos_itens_xml", []))),
            "descricoes_xml": sorted(set(getattr(d, "descricoes_itens_xml", []))),
            "descricoes_ml": ml["descricoes"] if ml else [],
            "periodos_faturamento_ml": ml["periodos_faturamento"] if ml else [],
            "sku_ml": ml["skus"] if ml else [],
            "operacoes_ml": ml["operacoes"] if ml else [],
            "linhas_planilha": ml["linhas"] if ml else [],
        }
    ctes = []
    for c in previa.transportes_d100:
        chaves = list(c.nfe_referenciadas)
        chave_nfe = chaves[0] if len(chaves) == 1 else None
        nfe = nfes.get(chave_nfe) if chave_nfe else None
        status = nfe["status"] if nfe else "NFE_SEM_VINCULO_UNICO"
        match_financeiro = False
        if nfe and status in {
            "COBRANCA_LOCALIZADA_SEM_HOMOLOGACAO", "SKU_DIVERGENTE_REVISAR"
        }:
            match_financeiro = (
                Decimal(nfe["frete_ml"]) ==
                Decimal(str(c.d100.get("VL_DOC", "0")))
            )
            if not match_financeiro:
                # Nunca aprovar valor divergente so porque o SKU confere.
                status = "VALOR_FRETE_DIVERGENTE"
            elif status == "COBRANCA_LOCALIZADA_SEM_HOMOLOGACAO":
                status = "FRETE_CTE_E_ML_CONFEREM_SEM_HOMOLOGACAO"
        if status == "ENVIO_LOCALIZADO_SEM_COBRANCA":
            status = "ENVIO_LOCALIZADO_SEM_COBRANCA_NO_RELATORIO"
        ctes.append({
            "numero_cte": c.d100.get("NUM_DOC", ""), "chave_cte": c.chave,
            "chave_nfe": chave_nfe, "numero_nfe": nfe["numero"] if nfe else "",
            "envio": nfe["envio"] if nfe else None,
            "frete_cte": c.d100.get("VL_DOC", ""),
            "frete_ml": nfe["frete_ml"] if nfe else None,
            "status": status,
            "id_e_valor_conferem": match_financeiro,
            "sku_xml": nfe["sku_xml"] if nfe else [],
            "descricoes_xml": nfe["descricoes_xml"] if nfe else [],
            "descricoes_ml": nfe["descricoes_ml"] if nfe else [],
            "periodos_faturamento_ml": nfe["periodos_faturamento_ml"] if nfe else [],
            "sku_ml": nfe["sku_ml"] if nfe else [],
            "operacoes_ml": nfe["operacoes_ml"] if nfe else [],
            "linhas_planilha": nfe["linhas_planilha"] if nfe else [],
        })
    com_cte = {ch for c in previa.transportes_d100 for ch in c.nfe_referenciadas}
    valor_cte_com_cobranca_identificada = sum(
        (Decimal(c["frete_ml"]) for c in ctes if c["id_e_valor_conferem"]),
        Decimal("0"),
    ).quantize(Decimal(".01"))
    # Auditar por padrao, sem pedir 1 conferencia por nota. O vinculo
    # financeiro por ID+valor nao e invalidado pela diferenca do SKU,
    # mas a mercadoria continua sujeita a verificacao documental.
    pares_sku = Counter()
    divergencias_multiplos_skus = 0
    for c in ctes:
        if c["status"] != "SKU_DIVERGENTE_REVISAR":
            continue
        if len(c["sku_xml"]) == 1 and len(c["sku_ml"]) == 1:
            pares_sku[(c["sku_xml"][0], c["sku_ml"][0])] += 1
        else:
            divergencias_multiplos_skus += 1
    padroes_sku = [
        {"sku_nfe": sku_xml, "sku_ml": sku_ml, "qtd_ctes": qtd}
        for (sku_xml, sku_ml), qtd in sorted(
            pares_sku.items(), key=lambda item: (-item[1], item[0])
        )
    ]
    pendentes_financeiros = [
        {
            "numero_cte": c["numero_cte"], "numero_nfe": c["numero_nfe"],
            "envio": c["envio"], "frete_cte": c["frete_cte"],
            "status": c["status"],
        }
        for c in ctes if not c["id_e_valor_conferem"]
    ]
    return {
        "tipo": "CONCILIACAO_FRETE_ML_NAO_TRANSMITIR",
        "arquivo": relatorio["arquivo"], "cnpj_previa": previa.cnpj,
        "cobertura_vendas_full": cobertura_full,
        "cnpj_titular_planilha": None,
        "qtd_envios_cobrados_planilha": relatorio["qtd_envios_cobrados"],
        "total_fretes_planilha": relatorio["total_frete_cobrado"],
        "qtd_cte": len(ctes),
        # Compativel com a versao anterior: somente 3 sem alerta SKU.
        "qtd_cte_com_frete_ml_vinculado": sum(
            c["status"] == "FRETE_CTE_E_ML_CONFEREM_SEM_HOMOLOGACAO" for c in ctes),
        # Evidencia financeira separada da conferência dos codigos dos produtos.
        "qtd_cte_id_e_valor_conferem": sum(c["id_e_valor_conferem"] for c in ctes),
        "frete_cte_com_id_e_valor_conferidos": str(valor_cte_com_cobranca_identificada),
        "qtd_cte_com_sku_divergente": sum(
            c["status"] == "SKU_DIVERGENTE_REVISAR" for c in ctes),
        "qtd_cte_sem_cobranca_no_relatorio": sum(
            c["status"] == "ENVIO_LOCALIZADO_SEM_COBRANCA_NO_RELATORIO" for c in ctes),
        "padroes_sku_divergentes": padroes_sku,
        "divergencias_multiplos_skus": divergencias_multiplos_skus,
        "ctes_pendentes_financeiros": pendentes_financeiros,
        "ctes": ctes,
        "nfes_sem_cte": [n for ch, n in nfes.items() if ch not in com_cte],
        "credito_icms_apropriado": None,
        "alertas": [
            "CNPJ titular da conciliacao ML nao identificado; conferir filial/matriz.",
            "Cobranca comercial nao equivale a credito fiscal; D190/E110 inalterados.",
            "SKU, data e valor sem ID de envio nao comprovam vinculo.",
            "SKU divergente nao desfaz match de ID e valor, mas exige conferencia "
            "NF-e x anuncio antes de homologar qualquer credito.",
            "Envio com valor zero neste periodo nao prova frete gratuito: "
            "conferir cobrancas e ajustes em periodos seguintes.",
            "Totais gerais do relatorio ML incluem outras vendas; nao atribuir "
            "todo o valor ao estabelecimento em apuracao.",
        ],
    }


def formatar_painel_fretes_ml(dados: Mapping[str, object]) -> str:
    linhas = [
        "CONFERENCIA FRETES MERCADO LIVRE - SOMENTE LEITURA / NAO TRANSMITIR",
        f"CNPJ EFD: {dados['cnpj_previa']} | Planilha: {dados['arquivo']}",
        f"Envios com cobranca: {dados['qtd_envios_cobrados_planilha']}",
        f"Fretes ML do relatorio: R$ {str(dados['total_fretes_planilha']).replace('.', ',')}",
        f"CT-e analisados: {dados['qtd_cte']}; sem divergencia de SKU: {dados['qtd_cte_com_frete_ml_vinculado']}",
        f"ID de envio + valor do frete coincidem: {dados['qtd_cte_id_e_valor_conferem']} CT-e"
        f" (R$ {str(dados['frete_cte_com_id_e_valor_conferidos']).replace('.', ',')})",
        f"Desse grupo, SKU divergente: {dados['qtd_cte_com_sku_divergente']}; "
        f"envio sem cobranca identificada no periodo: {dados['qtd_cte_sem_cobranca_no_relatorio']}",
        "Os totais do relatorio ML abrangem todos os envios, nao apenas "
        f"os {dados['qtd_cte']} CT-e do lote.",
        "CNPJ da conta ML: NAO INFORMADO; conferir titularidade.",
        "Nenhum credito de ICMS apropriado.",
        "",
    ]
    cobertura = dados.get("cobertura_vendas_full")
    if cobertura:
        linhas.extend((
            "COBERTURA DAS VENDAS FULL - CONFERENCIA POR ID, NAO APURACAO:",
            f"NF-e de saida no lote XML: {cobertura['nfes_saida_xml']}",
            f"Envios pagos no relatorio: {cobertura['envios_pagos_relatorio']}",
            f"Envios com NF-e vinculada por ID: {cobertura['envios_com_nfe_vinculada']}",
            f"Envios sem NF-e vinculada neste lote: {cobertura['envios_sem_nfe_vinculada_no_lote']}",
            f"NF-e sem ID de envio: {cobertura['nfes_sem_id_envio']}",
            "ATENCAO: envios do relatorio podem pertencer a outra conta, "
            "periodo ou CNPJ; nao representam automaticamente NF-e faltantes.",
            "Nao usar totais de envio como base de calculo de ICMS.",
            "",
        ))
    linhas.append("PENDENCIAS FINANCEIRAS - CONFERIR EM LOTE:")
    pendentes = dados.get("ctes_pendentes_financeiros")
    if pendentes is None:
        pendentes = [c for c in dados["ctes"] if not c["id_e_valor_conferem"]]
    if not pendentes:
        linhas.append("- Todos os CT-e tiveram ID+valor coincidentes, sem homologacao fiscal.")
    for c in pendentes:
        linhas.append(
            f"- CT-e {c['numero_cte']} / NF-e {c['numero_nfe']} | "
            f"envio {c['envio'] or 'SEM ID'} | frete R$ "
            f"{str(c['frete_cte']).replace('.', ',')} | {c['status']}"
        )
    linhas.extend(("", "PADROES DE DIVERGENCIA DE SKU - REVISAO POR GRUPO:"))
    padroes = dados.get("padroes_sku_divergentes", [])
    if padroes:
        linhas.append(
            f"{dados['qtd_cte_com_sku_divergente']} CT-e com SKU divergente; "
            f"{len(padroes)} pares de SKU unicos a verificar."
        )
        for p in padroes:
            linhas.append(
                f"- {p['sku_nfe']} (NF-e) x {p['sku_ml']} (ML): "
                f"{p['qtd_ctes']} CT-e"
            )
        if dados.get("divergencias_multiplos_skus", 0):
            linhas.append(
                f"- {dados['divergencias_multiplos_skus']} CT-e com varios SKU: "
                "revisao por documento necessaria."
            )
        linhas.append(
            "Agrupamento nao confirma tamanho/mercadoria enviada; "
            "nao alterar nota, credito fiscal nem frete automaticamente."
        )
    else:
        linhas.append("Nenhum par simples de SKU divergente a agrupar.")
    linhas.append("")
    for c in dados["ctes"]:
        linhas.append(
            f"CT-e {c['numero_cte']} / NF-e {c['numero_nfe']} | envio {c['envio'] or 'SEM ID'}"
            f" | frete CT-e {c['frete_cte']} | frete ML {c['frete_ml'] if c['frete_ml'] is not None else 'A CONFERIR'}"
            f" | ID+VALOR {'OK' if c['id_e_valor_conferem'] else 'PENDENTE'} | {c['status']}"
        )
        if c["status"] == "SKU_DIVERGENTE_REVISAR":
            linhas.append(
                f"  SKU NF-e: {', '.join(c['sku_xml']) or 'NAO INFORMADO'}"
                f" | SKU ML: {', '.join(c['sku_ml']) or 'NAO INFORMADO'}"
                f" | operacao ML: {', '.join(c['operacoes_ml']) or '-'}"
            )
        if c["status"] == "SKU_DIVERGENTE_REVISAR":
            linhas.append(
                "  Descricao NF-e: " + " / ".join(c["descricoes_xml"] or ["NAO INFORMADA"])
            )
            linhas.append(
                "  Descricao ML: " + " / ".join(c["descricoes_ml"] or ["NAO INFORMADA"])
            )
        if c["status"] == "ENVIO_LOCALIZADO_SEM_COBRANCA_NO_RELATORIO":
            linhas.append(
                "  Periodo de faturamento ML: " +
                ", ".join(c["periodos_faturamento_ml"] or ["NAO INFORMADO"]) +
                " | Sem cobranca neste relatorio nao significa frete gratuito."
            )
    linhas.append("NF-e sem CT-e no lote:")
    for n in dados["nfes_sem_cte"]:
        linhas.append(
            f"NF-e {n['numero']} | envio {n['envio'] or 'SEM ID'}"
            f" | frete ML {n['frete_ml'] or 'A CONFERIR'} | {n['status']}"
        )
    linhas.extend(dados["alertas"])
    linhas.append("SEM LANCAMENTO D100/D190/E110, SEM TRANSMISSAO.")
    return "\n".join(linhas)
