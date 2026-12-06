"""Montagem unificada de conferencia: EFD-ICMS/IPI por XML.

Agrega blocos fiscais atualmente escriturados e blocos auxiliares revisados.
Nunca gera TXT transmissivel: campos do E110, codigos UF, impostos e PVA
dependem de documentacao independente dos XMLs.
"""
from __future__ import annotations

from collections.abc import Mapping

from src.sped.gerador_xml_blocos_estrutura import memorizar_estrutura_complementar
from src.sped.gerador_xml_bloco_e import montar_memoria_e110_rascunho
from src.sped.gerador_xml_e111_e116 import preparar_e111_e116, CAMPOS_E111, CAMPOS_E111_2027, CAMPOS_E116
from src.sped.gerador_xml_integridade import conferir_integridade_documental
from src.sped.gerador_xml_auditoria_cde import auditar_registros_cde
from src.sped.gerador_xml_correcoes_cde import aplicar_correcoes_cde
from src.sped.gerador_xml_difal import preparar_memoria_e300_e310_por_uf
from src.sped.gerador_xml_e300_e310_e316 import preparar_e300_e310_e316, linhas_e300_e310_e316
from src.sped.gerador_xml_txt_rascunho import (
    _dados, diagnosticar_campos_txt_rascunho, montar_rascunho_txt, _linha,
)

_FISCAIS = ("0", "C", "D", "E")


def diagnosticar_montagem_integrada(preview: object) -> dict[str, object]:
    """Usa dados reais da previa no processo, mas devolve apenas diagnósticos.

    O TXT de teste serve aqui como representacao intermedia dos blocos
    fiscais; seus comentarios NAO sao considerados registros EFD. Nenhum
    arquivo PVA e gravado, mesmo se a estrutura estiver sem divergencias.
    """
    origem = _dados(preview)
    p, correcoes = aplicar_correcoes_cde(origem, origem.get("correcoes_cde_documentadas"))
    if p.get("tipo") != "PREVIA_NAO_TRANSMITIR" or p.get("apto_gerar_txt") is not False:
        raise ValueError("Montagem integrada exige previa nao transmissivel")
    cnpj = str(p["cnpj"])
    competencia = str(p["competencia"])
    uf = str(p["uf"])

    # Reutilizar o mesmo serializador dos blocos C/D/E; evita uma segunda
    # regra de valor/documento que poderia divergir do rascunho auditado.
    texto = montar_rascunho_txt(p)
    blocos_fiscais: dict[str, list[str]] = {bloco: [] for bloco in _FISCAIS}
    for linha in texto.splitlines():
        if not linha.startswith("|"):
            continue
        bloco = linha[1:2]
        if bloco not in blocos_fiscais:
            raise ValueError("Registro inesperado ao integrar blocos fiscais")
        blocos_fiscais[bloco].append(linha)

    campos = diagnosticar_campos_txt_rascunho(p)
    integridade = conferir_integridade_documental(p)
    auditoria_cde = auditar_registros_cde(p)
    e110 = montar_memoria_e110_rascunho(
        confirmacoes=p.get("confirmacoes_apuracao"),
        memoria_documental=p.get("memoria_pre_apuracao_e110"),
        cnpj=cnpj, competencia=competencia,
    )
    ajustes = preparar_e111_e116(
        confirmacoes=p.get("confirmacoes_bloco_e"),
        registro_e110=e110["registro_e110_candidato"],
        cnpj=cnpj, competencia=competencia,
    )
    # Inserir E111/E116 revisados apenas na memoria, em ordem de leiaute.
    # Os campos de apuracao e codigos da UF continuam nao homologados.
    registros_e_revisados: list[str] = []
    alertas_serializacao: set[str] = set()
    campos_e111 = CAMPOS_E111_2027 if int(competencia[-4:]) >= 2027 else CAMPOS_E111
    for item in ajustes["registros_e111_candidatos"]:
        registros_e_revisados.append(_linha("E111", item, list(campos_e111), alertas_serializacao))
    for item in ajustes["registros_e116_candidatos"]:
        registros_e_revisados.append(_linha("E116", item, list(CAMPOS_E116), alertas_serializacao))
    if registros_e_revisados:
        bloco_e = blocos_fiscais["E"]
        if not bloco_e[-1].startswith("|E990|"):
            raise ValueError("Bloco E sem encerramento E990")
        bloco_e[-1:-1] = registros_e_revisados
        bloco_e[-1] = f"|E990|{len(bloco_e)}|"
    declaracoes_difal = p.get("confirmacoes_difal_por_uf")
    apuracao_difal = preparar_e300_e310_e316(
        cnpj=cnpj, competencia=competencia, uf_origem=uf,
        declaracoes=declaracoes_difal,
        triagens=p.get("triagem_difal_nfe") or [],
    )
    registros_difal = linhas_e300_e310_e316(apuracao_difal)
    if registros_difal:
        bloco_e = blocos_fiscais["E"]
        if not bloco_e[-1].startswith("|E990|"):
            raise ValueError("Bloco E sem encerramento E990 para DIFAL")
        bloco_e[-1:-1] = registros_difal
        bloco_e[-1] = f"|E990|{len(bloco_e)}|"
    memoria = memorizar_estrutura_complementar(
        blocos_fiscais,
        cnpj=cnpj, competencia=competencia, uf=uf,
        declaracoes=p.get("confirmacoes_aplicabilidade"),
    )

    bloqueios: list[dict[str, str]] = []

    def adicionar(codigo: str, grupo: str, detalhe: str) -> None:
        bloqueios.append({"codigo": codigo, "grupo": grupo, "detalhe": detalhe})

    for item in correcoes["bloqueadas"]:
        adicionar("CORRECAO_DOCUMENTAL_DESATUALIZADA", str(item["registro"]),
                  f"{item['chave']} / {item['campo']}: {item['motivo']}")
    if memoria["blocos_nao_montados"]:
        adicionar(
            "BLOCOS_COMPLEMENTARES_PENDENTES", "B/G/H/K/1",
            "Revisar ou escriturar: " + ", ".join(memoria["blocos_nao_montados"]),
        )
    if memoria.get("diagnostico_estrutura"):
        for item in memoria["diagnostico_estrutura"]["achados"]:
            adicionar("ESTRUTURA_" + str(item["codigo"]), "ESTRUTURA", str(item["detalhe"]))

    # Campos apenas declarados, sem comprovacao, continuam pendentes para
    # apuracao, embora aparecam como valores no registro de teste E110.
    # Somente os 11 campos-base precisam de evidencia individual.
    # Os tres saldos de resultado sao derivados apos conciliacao; exigir
    # comprovacao individual tambem deles criaria pendencia impossivel.
    from src.sped.gerador_xml_apuracao import CAMPOS_E110
    faltantes_e110 = sorted(
        set(CAMPOS_E110) - set(e110["campos_documentados"])
    )
    if faltantes_e110:
        adicionar(
            "E110_SEM_DOCUMENTACAO_COMPLETA", "E110",
            f"{len(faltantes_e110)} campo(s) da apuracao sem referencia documental.",
        )
    if e110["campos_pendentes"]:
        adicionar(
            "E110_INCOMPLETO", "E110",
            f"{len(e110['campos_pendentes'])} campo(s) E110 nao informados.",
        )
    for item in ajustes["pendencias"]:
        adicionar(str(item["codigo"]), str(item["registro"]), str(item["mensagem"]))
    for item in apuracao_difal["pendencias"]:
        adicionar(str(item["codigo"]), "E300/E310/E316", f"{item['uf']}: {item['detalhe']}")
    if registros_difal:
        adicionar(
            "E300_E310_E316_CANDIDATOS", "E",
            "Apuracoes por UF incorporadas somente a memoria; falta comprovacao final e PVA.",
        )
    if registros_e_revisados:
        adicionar(
            "DETALHES_E111_E116_CANDIDATOS", "E",
            "E111/E116 incluidos apenas na memoria estrutural; conferir codigos UF, valores e PVA.",
        )
    if ajustes["rascunhos_e111_nao_revisados"] or ajustes["rascunhos_e116_nao_revisados"]:
        adicionar(
            "DETALHES_E111_E116_EM_REVISAO", "E",
            "Registros E111/E116 nao revisados permanecem fora da memoria estrutural.",
        )

    for campo, qtd in campos["campos_a_conferir"].items():
        adicionar("CAMPO_" + campo.replace(".", "_"), "CAMPOS", f"{qtd} ocorrencia(s): {campo}")
    for item in integridade["achados"]:
        adicionar(str(item["codigo"]), str(item["registro"]), str(item["detalhe"]))
    for item in auditoria_cde["achados"]:
        adicionar(
            "CDE_" + str(item["codigo"]), str(item["registro"]),
            f"{item['campo'] or 'GERAL'} / {item['chave'] or 'SEM CHAVE'}: "
            f"{item['detalhe']} ({item['classificacao']})",
        )
    triagens_difal = p.get("triagem_difal_nfe") or []
    if not isinstance(triagens_difal, list):
        raise ValueError("Triagem DIFAL/FCP precisa ser lista")
    memoria_difal = preparar_memoria_e300_e310_por_uf(
        triagens_difal, uf_origem=uf,
    )
    ufs_difal = sorted(memoria_difal["ufs_destino"])
    if ufs_difal or any(
        isinstance(doc, Mapping) and doc.get("c101_candidato") is not None
        for doc in p.get("documentos") or []
    ):
        adicionar(
            "DIFAL_FCP_E300_PENDENTE", "C101/E300",
            "Revisar DIFAL/FCP e a apuracao E300/E310/E316 "
            "por UF, com guias, creditos, saldos e devolucoes comprovados.",
        )
    for uf_destino, dados_uf in memoria_difal["ufs_destino"].items():
        if dados_uf["chaves_para_revisar"]:
            adicionar(
                "DIFAL_XML_INCOMPLETO_" + uf_destino, "DIFAL/FCP",
                f"{uf_destino}: {len(dados_uf['chaves_para_revisar'])} NF-e(s) "
                "com indicadores ou totais DIFAL/FCP a conferir.",
            )
    adicionar(
        "HOMOLOGACAO_FISCAL_PENDENTE", "GERAL",
        "Cadastro, regras da UF, inventario e apuracoes devem ser revisados integralmente.",
    )
    adicionar("PVA_NAO_EXECUTADO", "PVA", "Arquivo ainda nao validado no PVA.")

    return {
        "tipo": "DIAGNOSTICO_MONTAGEM_EFD_INTEGRADA_NAO_TRANSMITIR",
        "cnpj": cnpj, "competencia": competencia, "uf": uf,
        "linhas_blocos_fiscais": {bloco: len(v) for bloco, v in blocos_fiscais.items()},
        "linhas_estrutura_candidata": len(memoria["registros_candidatos"]),
        # Uso interno do exportador condicionado: jamais incluir estas linhas
        # em relatorios da tela nem em logs (podem conter dados pessoais).
        "_registros_candidatos_internos": tuple(memoria["registros_candidatos"]),
        "estrutura_montada": bool(memoria["registros_candidatos"]),
        "blocos_complementares_nao_montados": list(memoria["blocos_nao_montados"]),
        "blocos_com_registros_exigidos": list(memoria["blocos_com_registros_exigidos"]),
        "registros_e111_candidatos_nao_exportados": len(ajustes["registros_e111_candidatos"]),
        "registros_e116_candidatos_nao_exportados": len(ajustes["registros_e116_candidatos"]),
        "registros_e_revisados_na_memoria": len(registros_e_revisados),
        "registros_difal_na_memoria": len(registros_difal),
        "auditoria_cde_bloqueios": auditoria_cde["bloqueios"],
        "auditoria_cde_revisoes": auditoria_cde["para_revisar"],
        "auditoria_cde_por_registro": auditoria_cde["por_registro"],
        "correcoes_cde_aplicadas_memoria": correcoes["quantidade_aplicadas"],
        "correcoes_cde_bloqueadas": correcoes["quantidade_bloqueadas"],
        "ufs_difal_a_revisar": list(apuracao_difal["ufs_sem_candidato"]),
        "difal_fcp_por_uf": {
            uf_destino: {
                "qtd_nfe": dados_uf["qtd_nfe"],
                "qtd_c101_candidatos": dados_uf["qtd_c101_candidatos"],
                "difal_documental": dados_uf["difal_documental"],
                "fcp_documental": dados_uf["fcp_documental"],
                "qtd_chaves_para_revisar": len(dados_uf["chaves_para_revisar"]),
                "e300_e310_prontos": False,
                "e316_pronto": False,
            }
            for uf_destino, dados_uf in memoria_difal["ufs_destino"].items()
        },
        "pendencias": bloqueios,
        "quantidade_pendencias": len(bloqueios),
        "apto_pva": False,
        "apto_transmitir": False,
    }


def formatar_montagem_integrada(resultado: Mapping[str, object]) -> str:
    """Painel humano com resultados e proximas correcoes, sem dados privados."""
    contagens = resultado["linhas_blocos_fiscais"]
    linhas = [
        "MONTAGEM INTEGRADA EFD ICMS/IPI - SOMENTE CONFERENCIA",
        f"CNPJ {resultado['cnpj']} | {resultado['competencia']} | UF {resultado['uf']}",
        "Blocos fiscais: " + ", ".join(f"{b}={contagens[b]}" for b in _FISCAIS),
        "Estrutura de blocos e totalizadores: " +
        ("CANDIDATA, NAO HOMOLOGADA" if resultado["estrutura_montada"] else "INCOMPLETA"),
        f"Linhas candidatas em memoria: {resultado['linhas_estrutura_candidata']}",
        f"E111 aguardando: {resultado['registros_e111_candidatos_nao_exportados']} | "
        f"E116 aguardando: {resultado['registros_e116_candidatos_nao_exportados']}",
        f"Registros E111/E116 na memoria: {resultado['registros_e_revisados_na_memoria']}",
        f"Registros E300/E310/E316 na memoria: {resultado['registros_difal_na_memoria']}",
        "UFs pendentes de DIFAL: " + (", ".join(resultado["ufs_difal_a_revisar"]) or "nenhuma detectada"),
        f"UFs com triagem DIFAL/FCP: {len(resultado['difal_fcp_por_uf'])}",
        f"Correcoes documentadas aplicadas so na memoria: {resultado['correcoes_cde_aplicadas_memoria']} | bloqueadas: {resultado['correcoes_cde_bloqueadas']}",
        f"Auditoria C/D/E: {resultado['auditoria_cde_bloqueios']} bloqueio(s), "
        f"{resultado['auditoria_cde_revisoes']} revisao(oes)",
        f"Bloqueios apontados: {resultado['quantidade_pendencias']}",
        "",
        "PROXIMAS CORRECOES:",
    ]
    for item in resultado["pendencias"]:
        linhas.append(f"- [{item['grupo']}] {item['codigo']}: {item['detalhe']}")
    linhas.extend((
        "",
        "Nenhum registro completo foi exportado para transmissao.",
        "A conferência estrutural nao substitui a validacao no PVA.",
    ))
    return "\n".join(linhas)
