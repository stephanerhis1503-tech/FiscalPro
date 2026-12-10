"""Triagem operacional dos bloqueios EFD-ICMS/IPI por natureza e evidencia.

Nao substitui o motor fiscal: consome o painel RECALCULADO, resume avisos
repetidos e separa divergencias estruturais de dados/tributos pendentes.
Sempre retorna estado nao transmissivel e nao presume falta de CT-e,
credito, baixa de guia ou ausencia de movimento.
"""
from __future__ import annotations

from collections.abc import Mapping
from collections import defaultdict

from src.sped.gerador_xml_txt_rascunho import _dados
from src.sped.gerador_xml_operacoes_lote import resumir_operacoes_lote, formatar_resumo_operacoes_lote

_GRUPOS = (
    "ESTRUTURA_E_LAYOUT",
    "CADASTROS",
    "DOCUMENTOS_E_CONCILIACAO",
    "TRIBUTACAO_E_CREDITOS",
    "APURACAO_E_RECOLHIMENTOS",
    "VALIDACAO_OFICIAL",
)
_CADASTROS = frozenset((
    "CATALOGO_NAO_CONFERIDO",
    "CAD_NOME_CONTADOR", "CAD_CPF_CONTADOR", "CAD_CRC_CONTADOR",
    "CAD_RAZAO_SOCIAL", "CAD_IE", "CAD_CODIGO_MUNICIPIO",
    "CAD_PERFIL_EFD", "CAD_IND_ATIV",
))
_DOCUMENTOS = frozenset((
    "ENTRADA_SEM_DATA", "DOCUMENTO_STATUS", "CTE_SEM_DATA",
    "NFE_SEM_CTE", "CONCILIACAO_PENDENTE",
))
_ESTRUTURA = frozenset(("DEMAIS_REGISTROS", "BLOCOS_APLICABILIDADE"))
_VALIDACAO = frozenset(("PVA_PENDENTE",))
_CREDITOS = frozenset(("CTE_CREDITO_NAO_CLASSIFICADO",))


def _grupo(codigo: str, registro: str) -> str:
    if codigo in _CADASTROS or codigo.startswith("CAD_"):
        return "CADASTROS"
    if codigo in _DOCUMENTOS:
        return "DOCUMENTOS_E_CONCILIACAO"
    if codigo in _CREDITOS or "CREDITO" in codigo or "TRANSFERENCIA" in codigo:
        return "TRIBUTACAO_E_CREDITOS"
    if codigo in _ESTRUTURA or codigo.startswith(("BLOCO_A_ESCRITURAR_", "BLOCOS_")):
        return "ESTRUTURA_E_LAYOUT"
    if codigo in _VALIDACAO or "PVA" in codigo:
        return "VALIDACAO_OFICIAL"
    if codigo.startswith(("ICMS_", "E110", "E116", "E300", "DIFAL")) or registro.startswith(("E1", "E3")):
        return "APURACAO_E_RECOLHIMENTOS"
    return "DOCUMENTOS_E_CONCILIACAO"


def _numero(valor: object) -> int:
    if isinstance(valor, bool):
        return 0
    try:
        return max(0, int(valor))
    except (ValueError, TypeError):
        return 0


def triagem_prioritaria_efd(
    preview: object,
    painel: Mapping[str, object],
) -> dict[str, object]:
    """Agrupa ocorrencias sem chamar ausencia documental de erro estrutural.

    A contagem de bloqueios fiscais corresponde ao painel, nao ao numero
    de tarefas agrupadas. Nenhum dado original e mutado.
    """
    p = _dados(preview)
    if not isinstance(painel, Mapping):
        raise ValueError("Painel de pre-fechamento invalido")
    for campo in ("cnpj", "competencia", "uf"):
        if str(p.get(campo) or "") != str(painel.get(campo) or ""):
            raise ValueError("Painel pertence a outro CNPJ, competencia ou UF")
    agrupados: dict[tuple[str, str, str, str], dict[str, object]] = {}
    fiscais = painel.get("pendencias_fiscais") or []
    estruturais = painel.get("pendencias_estruturais") or []
    if not isinstance(fiscais, list) or not isinstance(estruturais, list):
        raise ValueError("Pendencias do painel devem ser listas")

    for item in fiscais:
        if not isinstance(item, Mapping):
            raise ValueError("Pendencia fiscal invalida")
        codigo = str(item.get("codigo") or "SEM_CODIGO")
        reg = str(item.get("registro") or "GERAL")
        grupo = _grupo(codigo, reg)
        mensagem = str(item.get("mensagem") or "Revisao documental pendente")
        acao = str(item.get("proxima_acao") or "Conferir documentacao")
        chave = (grupo, codigo, reg, mensagem)
        if chave not in agrupados:
            agrupados[chave] = {
                "grupo": grupo, "codigo": codigo, "registro": reg,
                "descricao": mensagem, "proxima_acao": acao,
                "ocorrencias": 0, "situacao": "PENDENTE_DE_REVISAO",
                "origem": "PRE_FECHAMENTO_RECALCULADO",
            }
        agrupados[chave]["ocorrencias"] += 1

    for item in estruturais:
        if not isinstance(item, Mapping):
            raise ValueError("Divergencia estrutural invalida")
        codigo = str(item.get("codigo") or "SEM_CODIGO")
        reg = str(item.get("registro") or "GERAL")
        detalhe = str(item.get("detalhe") or "Revisar integridade")
        chave = ("ESTRUTURA_E_LAYOUT", codigo, reg, detalhe)
        if chave not in agrupados:
            agrupados[chave] = {
                "grupo": "ESTRUTURA_E_LAYOUT", "codigo": codigo,
                "registro": reg, "descricao": detalhe,
                "proxima_acao": "Conferir documento, grupos e contagens antes do PVA.",
                "ocorrencias": 0, "situacao": "DIVERGENCIA_DETECTADA",
                "origem": "INTEGRIDADE_DOCUMENTAL",
            }
        agrupados[chave]["ocorrencias"] += 1

    por_grupo: dict[str, list[dict[str, object]]] = {grupo: [] for grupo in _GRUPOS}
    for valor in agrupados.values():
        por_grupo[valor["grupo"]].append(valor)
    for itens in por_grupo.values():
        itens.sort(key=lambda x: (
            0 if x["situacao"] == "DIVERGENCIA_DETECTADA" else 1,
            -int(x["ocorrencias"]), str(x["registro"]), str(x["codigo"]),
        ))

    resumo = p.get("resumo") or {}
    if not isinstance(resumo, Mapping):
        resumo = {}
    transportes = resumo.get("transportes_cte") or p.get("conciliacao_cte") or {}
    if not isinstance(transportes, Mapping):
        transportes = {}
    cde = painel.get("auditoria_cde") or {}
    if not isinstance(cde, Mapping):
        raise ValueError("Resumo C/D/E invalido")
    bloqueadas = cde.get("detalhes_correcoes_bloqueadas") or []
    if not isinstance(bloqueadas, list):
        raise ValueError("Correcoes bloqueadas devem ser lista")
    campos_pendentes = painel.get("pendencias_campos") or {}
    if not isinstance(campos_pendentes, Mapping):
        raise ValueError("Campos a conferir invalidos")
    operacoes = resumir_operacoes_lote(p)
    # Em JSON antigos ou em exportacoes parciais, 'resumo' pode nao
    # existir. Nao exibir zero se as chaves presentes na previa mostram
    # referencias fora do lote ou saidas sem documento de transporte.
    refs_resumo = resumo.get("nfe_referenciadas_fora_lote")
    refs_operacoes = operacoes["referencias_fora_lote"]
    if isinstance(refs_resumo, (list, tuple, set)):
        refs_contagem = len(refs_resumo)
    else:
        refs_contagem = refs_operacoes
    sem_cte_resumo = transportes.get("nfes_sem_cte_correspondente_no_lote")
    if isinstance(sem_cte_resumo, (list, tuple, set)):
        sem_cte_contagem = len(sem_cte_resumo)
    else:
        sem_cte_contagem = operacoes["nfe_saida_sem_cte"]
    divergencias_resumo = []
    if refs_contagem != refs_operacoes:
        divergencias_resumo.append(
            f"Referencias fora do lote: resumo {refs_contagem}; "
            f"cruzamento por chave {refs_operacoes}."
        )
    if sem_cte_contagem != operacoes["nfe_saida_sem_cte"]:
        divergencias_resumo.append(
            f"NF-e de saida sem CT-e: resumo {sem_cte_contagem}; "
            f"cruzamento por chave {operacoes['nfe_saida_sem_cte']}."
        )
    return {
        "tipo": "TRIAGEM_PENDENCIAS_EFD_NAO_TRANSMITIR",
        "operacoes_lote": operacoes,
        "divergencias_resumo_conciliacao": divergencias_resumo,
        "cnpj": p["cnpj"], "competencia": p["competencia"], "uf": p["uf"],
        "grupos": por_grupo,
        "qtd_bloqueios_fiscais": _numero(painel.get("bloqueios_fiscais")),
        "qtd_divergencias_integridade": _numero(painel.get("bloqueios_estruturais")),
        "qtd_campos_a_conferir": _numero(painel.get("campos_pendentes")),
        "qtd_bloqueios_cde_apos_correcoes": _numero(cde.get("bloqueios_remanescentes")),
        "qtd_correcoes_documentadas_memoria": _numero(cde.get("correcoes_aplicadas_memoria")),
        "correcoes_desatualizadas": [
            {
                "registro": str(x.get("registro") or ""),
                "campo": str(x.get("campo") or ""),
                "chave": str(x.get("chave") or ""),
                "motivo": str(x.get("motivo") or ""),
            } for x in bloqueadas if isinstance(x, Mapping)
        ],
        "campos_por_registro": dict(sorted(
            (str(k), _numero(v)) for k, v in campos_pendentes.items()
        )),
        "referencias_nfe_fora_lote": refs_contagem,
        "nfe_sem_cte_no_lote": sem_cte_contagem,
        "ctes_no_lote": _numero(transportes.get("qtd_ctes")) or operacoes["ctes_identificados"],
        "alerta": (
            "Documentos referenciados fora do lote e NF-e sem CT-e vinculado "
            "nao representam, isoladamente, irregularidade fiscal."
        ),
        "apto_pva": False,
        "apto_transmitir": False,
    }


def formatar_triagem_prioritaria_efd(diagnostico: Mapping[str, object]) -> str:
    """Resumo por natureza, com proximas acoes e separacao de evidencias."""
    linhas = [
        "TRIAGEM PRIORITARIA EFD - SOMENTE LEITURA / NAO TRANSMITIR",
        f"CNPJ {diagnostico['cnpj']} | {diagnostico['competencia']} | UF {diagnostico['uf']}",
        f"Bloqueios fiscais apontados: {diagnostico['qtd_bloqueios_fiscais']}",
        f"Divergencias de integridade: {diagnostico['qtd_divergencias_integridade']}",
        f"Campos a conferir: {diagnostico['qtd_campos_a_conferir']}",
        f"Bloqueios C/D/E restantes: {diagnostico['qtd_bloqueios_cde_apos_correcoes']}",
        f"Correcoes aplicadas apenas em memoria: {diagnostico['qtd_correcoes_documentadas_memoria']}",
        "",
    ]
    rotulos = {
        "ESTRUTURA_E_LAYOUT": "1. ESTRUTURA E LAYOUT",
        "CADASTROS": "2. CADASTROS FISCAIS",
        "DOCUMENTOS_E_CONCILIACAO": "3. DOCUMENTOS E CONCILIACAO",
        "TRIBUTACAO_E_CREDITOS": "4. TRIBUTACAO E CREDITOS",
        "APURACAO_E_RECOLHIMENTOS": "5. APURACAO E RECOLHIMENTOS",
        "VALIDACAO_OFICIAL": "6. VALIDACAO OFICIAL",
    }
    for grupo in _GRUPOS:
        linhas.append(rotulos[grupo])
        itens = diagnostico["grupos"][grupo]
        if not itens:
            linhas.append("- Nenhum apontamento deste grupo na prechecagem parcial.")
        for item in itens:
            linhas.append(
                f"- {item['codigo']} [{item['registro']}] "
                f"({item['ocorrencias']} ocorrencia(s), {item['situacao']}): "
                f"{item['descricao']}"
            )
            linhas.append("  Acao: " + str(item["proxima_acao"]))
        linhas.append("")
    linhas.append(formatar_resumo_operacoes_lote(diagnostico["operacoes_lote"]))
    linhas.append("")
    linhas.extend((
        "CONCILIACAO DOCUMENTAL (NAO E ERRO CONFIRMADO):",
        f"- {diagnostico['ctes_no_lote']} CT-e no lote.",
        f"- {diagnostico['referencias_nfe_fora_lote']} NF-e referenciadas fora do lote.",
        f"- {diagnostico['nfe_sem_cte_no_lote']} NF-e sem CT-e relacionado no lote.",
        "- " + str(diagnostico["alerta"]),
        *(["- ATENCAO: divergencia entre resumo e cruzamento por chave:"] +
          ["  " + item for item in diagnostico.get("divergencias_resumo_conciliacao", [])]
          if diagnostico.get("divergencias_resumo_conciliacao") else []),
        "",
        "CORRECOES QUE PERDERAM A REFERENCIA:",
    ))
    if not diagnostico["correcoes_desatualizadas"]:
        linhas.append("- Nenhuma na previa recalculada.")
    for item in diagnostico["correcoes_desatualizadas"]:
        linhas.append(
            f"- {item['registro']}.{item['campo']} {item['chave']}: {item['motivo']}"
        )
    linhas.extend((
        "",
        "Conferir documentos, enquadramento, apuracoes e estrutura no PVA.",
        "Esta triagem nao prova completude da EFD nem autoriza transmissao.",
    ))
    return "\n".join(linhas)
