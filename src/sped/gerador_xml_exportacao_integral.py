"""Montagem integral do TXT em memoria com bloqueio fiscal explicito.

Nunca salva campos de XML nao aprovados como EFD pronta. O gate nao
substitui validacao de leiaute pelo PVA ou reconciliacao fiscal.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from pathlib import Path

from src.sped.gerador_xml_montagem_integrada import diagnosticar_montagem_integrada
from src.sped.gerador_xml_estrutura_efd import diagnosticar_estrutura_efd
from src.sped.gerador_xml_txt_rascunho import _dados, diagnosticar_campos_txt_rascunho
from src.sped.gerador_xml_correcoes_cde import aplicar_correcoes_cde
from src.sped.gerador_xml_apuracao import obter_cod_fin_efd_confirmado


def preparar_exportacao_integral(previa: object) -> dict[str, object]:
    """Consolida exigencias reais; nao mascara falta documental com zero."""
    dados = _dados(previa)
    montagem = diagnosticar_montagem_integrada(previa)
    linhas = list(montagem.get("_registros_candidatos_internos") or ())
    # O TXT/montagem integrada usa as correcoes documentadas. O painel deve
    # contar as MESMAS linhas corrigidas, nao a previa XML original, senao
    # exibe falsamente "83 pendentes" apos a revisao de D190 em lote.
    memoria_corrigida, resultado_correcoes = aplicar_correcoes_cde(
        dados, dados.get("correcoes_cde_documentadas"),
    )
    diagnostico_campos = diagnosticar_campos_txt_rascunho(memoria_corrigida)
    pendentes_por_campo = {
        str(campo): int(qtd)
        for campo, qtd in (diagnostico_campos.get("campos_a_conferir") or {}).items()
        if int(qtd) > 0
    }
    registros_c170_proprios = sum(
        len(doc.get("c170") or [])
        for doc in (dados.get("documentos") or [])
        if str((doc.get("c100") or {}).get("COD_MOD") or "") == "55"
        and str((doc.get("c100") or {}).get("IND_EMIT") or "") == "0"
    )
    bloqueios: list[dict[str, str]] = []
    vistos: set[tuple[str, str]] = set()

    def exigir(codigo: str, grupo: str, detalhe: str) -> None:
        identidade = (codigo, detalhe)
        if identidade not in vistos:
            vistos.add(identidade)
            bloqueios.append({"codigo": codigo, "grupo": grupo, "detalhe": detalhe})

    # Nunca inferir completude do lote a partir do conjunto XML apresentado.
    exigir("CONCILIACAO_EXTERNA_PENDENTE", "C/D",
           "Completude de NF-e, CT-e, devolucoes, referencias e eventos "
           "precisa ser conciliada com fontes externas.")
    catalogo = dados.get("diagnostico_catalogo") or {}
    if not catalogo.get("catalogo_homologado"):
        exigir("CATALOGO_FISCAL_PENDENTE", "0200",
               "Cadastro interno, NCM/CEST, unidade e estoque nao homologados.")
    for item in montagem["pendencias"]:
        codigo = str(item["codigo"])
        # Pendencia generica de PVA e intrinsicamente posterior a exportacao,
        # mas nunca significa que o TXT esta validado ou transmitivel.
        if codigo == "PVA_NAO_EXECUTADO":
            continue
        exigir(codigo, str(item["grupo"]), str(item["detalhe"]))

    # Confirmacao E110 so esta documentada quando ha evidencia individual.
    confirmacoes = dados.get("confirmacoes_apuracao") or {}
    campos = confirmacoes.get("campos_e110_documentados") or {}
    if "VL_SLD_CREDOR_ANT" not in campos:
        exigir("SALDO_ANTERIOR_SEM_EVIDENCIA", "E110",
               "Declaracao do saldo credor anterior exige referencia ao "
               "registro E110 da competencia anterior.")
    if not linhas:
        exigir("ESTRUTURA_INTEGRAL_INCOMPLETA", "0/9",
               "Faltam blocos obrigatorios ou seus registros detalhados.")
    else:
        diagnostico = diagnosticar_estrutura_efd(linhas)
        for achado in diagnostico["achados"]:
            exigir("ESTRUTURA_" + str(achado["codigo"]), str(achado["bloco"]),
                   str(achado["detalhe"]))

    # O total de linhas estruturais pode zerar antes da conferencia
    # tributaria dos registros individuais: explicar o motivo exato.
    motivos_estrutura: list[str] = []
    faltam_blocos = list(montagem.get("blocos_complementares_nao_montados") or ())
    if faltam_blocos:
        motivos_estrutura.append(
            "Blocos auxiliares sem montagem: " + ", ".join(faltam_blocos) + "."
        )
        if "1" in faltam_blocos:
            itens = (dados.get("confirmacoes_aplicabilidade") or {}).get("blocos") or {}
            bloco1 = itens.get("1") or {}
            situacao = bloco1.get("situacao")
            indicadores = bloco1.get("indicadores_1010") or {}
            if situacao == "REGISTROS_ADICIONAIS_A_ESCRITURAR":
                motivos_estrutura.append(
                    "Bloco 1: marcado A ESCRITURAR. A revisao do 1010 nao "
                    "monta automaticamente os registros adicionais exigidos. "
                    "Se a conferencia confirmar que nao ha outros registros, "
                    "reclassifique expressamente para SEM REGISTROS ADICIONAIS."
                )
            elif situacao == "SEM_REGISTROS_ADICIONAIS":
                motivos_estrutura.append(
                    "Bloco 1: revisar estrutura/indicadores do 1010 "
                    "e verificar outros achados estruturais."
                )
            else:
                motivos_estrutura.append("Bloco 1: falta a revisao de aplicabilidade.")
            if not indicadores:
                motivos_estrutura.append(
                    "Registro 1010: ainda nao ha 13 respostas S/N salvas no periodo."
                )
    if not linhas:
        for achado in (
            montagem.get("pendencias") or ()
        ):
            if str(achado.get("codigo", "")).startswith("ESTRUTURA_"):
                motivos_estrutura.append(
                    "Estrutura: " + str(achado.get("detalhe") or "inconsistencia")
                )
                if len(motivos_estrutura) >= 6:
                    break
        if not motivos_estrutura:
            motivos_estrutura.append(
                "A memoria integral ainda nao passou pela validacao estrutural."
            )

    # A montagem nao verifica todos os campos/ordem de cada tipo pelo PVA.
    # Sao necessarias verificacoes oficiais antes de permitir exportacao
    # como EFD completa, inclusive regras estaduais e eventos.
    por_grupo = Counter(b["grupo"] for b in bloqueios)
    linhas_fiscais = montagem.get("linhas_blocos_fiscais") or {}
    # Mostrar progresso verdadeiro: 0 linhas de EFD integral nao significa
    # que a montagem dos blocos 0/C/D/E foi perdida.
    total_fiscais = sum(int(linhas_fiscais.get(x, 0)) for x in ("0", "C", "D", "E"))
    grupos_prioridade = {
        "DOCUMENTOS": ("CONCILIACAO_EXTERNA_PENDENTE",),
        "CTE_TRIBUTACAO": ("D190", "D100/D190"),
        "E110_APURACAO": ("E110",),
        "DIFAL": ("C101/E300", "E300/E310/E316", "DIFAL/FCP"),
        "BLOCOS": ("B/G/H/K/1", "0/9", "ESTRUTURA"),
        "CADASTRO": ("0200", "0150", "0190"),
        "AJUSTES_E": ("E111", "E116", "E110/E111", "E110/E116"),
    }
    resumo_pendencias = {}
    for categoria, grupos in grupos_prioridade.items():
        if categoria == "DOCUMENTOS":
            qtd = sum(x["codigo"] in grupos for x in bloqueios)
        else:
            qtd = sum(x["grupo"] in grupos for x in bloqueios)
        resumo_pendencias[categoria] = qtd
    return {
        "tipo": "PRE_VALIDACAO_EXPORTACAO_INTEGRAL_NAO_HOMOLOGADA",
        "cnpj": str(dados["cnpj"]),
        "competencia": str(dados["competencia"]),
        "uf": str(dados["uf"]),
        "linhas_estruturais_candidatas": len(linhas),
        "linhas_fiscais_parciais": total_fiscais,
        "linhas_fiscais_por_bloco": dict(linhas_fiscais),
        "campos_pva_em_lote": dict(sorted(pendentes_por_campo.items())),
        "correcoes_cde_declaradas": resultado_correcoes["total_declaradas"],
        "correcoes_cde_aplicadas": resultado_correcoes["quantidade_aplicadas"],
        "correcoes_cde_bloqueadas": resultado_correcoes["quantidade_bloqueadas"],
        "c170_emissao_propria_suprimidos_txt": registros_c170_proprios,
        "motivos_estrutura": motivos_estrutura,
        "resumo_frentes": resumo_pendencias,
        "tipos_registros": dict(sorted(Counter(
            linha.split("|")[1] for linha in linhas
        ).items())),
        "pendencias": bloqueios,
        "total_pendencias": len(bloqueios),
        "pendencias_por_grupo": dict(sorted(por_grupo.items())),
        "estruturalmente_montado": bool(linhas),
        "apto_exportar_efd_definitiva": False,
        "apto_pva": False,
        "apto_transmitir": False,
    }


def formatar_pre_validacao_integral(relatorio: Mapping[str, object]) -> str:
    """Resumo acionavel sem repetir 80 linhas de apontamentos por campo."""
    frentes = relatorio.get("resumo_frentes") or {}
    linhas = [
        "GERADOR SPED FISCAL - FECHAMENTO DA EXPORTACAO",
        f"CNPJ {relatorio['cnpj']} | {relatorio['competencia']} | UF {relatorio['uf']}",
        f"Linhas fiscais 0/C/D/E ja montadas: {relatorio.get('linhas_fiscais_parciais', 0)}",
        f"Linhas estruturais candidatas para EFD integral: {relatorio['linhas_estruturais_candidatas']}",
        f"Ocorrencias tecnicas totais (inclui apontamentos repetidos): {relatorio['total_pendencias']}",
        "Somente conferencia; ainda NAO e TXT valido para PVA.",
        "",
    ]
    if relatorio.get("motivos_estrutura"):
        linhas.extend((
            "POR QUE A ESTRUTURA NAO FOI MONTADA:",
            *(f"- {motivo}" for motivo in relatorio["motivos_estrutura"]),
            "",
        ))
    por_campo = relatorio.get("campos_pva_em_lote") or {}
    linhas.append("CONTROLE PVA EM LOTE - CORRECOES REAPROVEITAVEIS DE 11/2026:")
    linhas.append(
        "- Correcoes C/D documentadas: "
        f"{relatorio.get('correcoes_cde_declaradas', 0)} declaradas; "
        f"{relatorio.get('correcoes_cde_aplicadas', 0)} aplicadas; "
        f"{relatorio.get('correcoes_cde_bloqueadas', 0)} bloqueadas."
    )
    if relatorio.get("correcoes_cde_bloqueadas", 0):
        linhas.append(
            "- ATENCAO: revisao de grupo/chave alterada; conferir os bloqueios "
            "na aba Auditoria C/D/E antes de validar no PVA."
        )
    linhas.append(
        "- NF-e saida propria: " + str(
            relatorio.get("c170_emissao_propria_suprimidos_txt", 0)
        ) + " C170 de emissao propria omitidos do TXT (itens preservados no JSON)."
    )
    if por_campo:
        linhas.append("- Campos ainda pendentes APOS as correcoes C/D documentadas "
                      "(pre-checagem local, nao erros confirmados do PVA):")
        for campo, qtd in sorted(
            por_campo.items(), key=lambda item: (-int(item[1]), item[0])
        )[:18]:
            linhas.append(f"  {campo}: {qtd} pendente(s)")
        if len(por_campo) > 18:
            linhas.append(f"  E outros {len(por_campo)-18} campo(s): consultar abas detalhadas.")
    else:
        linhas.append("- Nenhum campo vazio detectado APOS as correcoes na pre-checagem local.")
    linhas.extend((
        "- D100/D190: conferir CST, base, ICMS, reducao e campos de transporte em lote, "
        "sem presumir credito.",
        "- E110/E116: conciliar obrigacao e apuracao do periodo em conjunto.",
        "- E310/E316: conciliar obrigacoes DIFAL/FCP POR UF e guias do periodo.",
        "- A validacao de novembro serve como REGRA, nunca como fonte dos valores de dezembro.",
        "",
        "FRENTES PRIORITARIAS:",
        f"- Conciliacao completa de NF-e, CT-e e eventos: {frentes.get('DOCUMENTOS', 0)}",
        f"- CT-e / D190: {frentes.get('CTE_TRIBUTACAO', 0)} ocorrencia(s), revisar tratamento fiscal",
        f"- ICMS proprio / E110: {frentes.get('E110_APURACAO', 0)} ocorrencia(s)",
        f"- DIFAL/FCP por UF: {frentes.get('DIFAL', 0)} ocorrencia(s)",
        f"- Blocos complementares e encerramentos: {frentes.get('BLOCOS', 0)} ocorrencia(s)",
        f"- Cadastro de itens/unidades/participantes: {frentes.get('CADASTRO', 0)} ocorrencia(s)",
        f"- Ajustes e obrigacoes E111/E116: {frentes.get('AJUSTES_E', 0)} ocorrencia(s)",
        "",
        "O detalhe por campo e chave permanece nas abas Auditoria C/D/E,",
        "Aplicabilidade, E110, DIFAL e CT-e / Credito.",
        "Nao presumir credito, ausencia de movimento ou saldo zero.",
        "Nao importar este rascunho no PVA ou transmitir.",
    ))
    return "\n".join(linhas)



def conferir_requisitos_teste_pva(
    previa: object, relatorio: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """Pre-check rapido para gerar um TXT DE TESTE; nao homologa impostos.

    Diferencia impedimentos de exportacao (0000/0005/estrutura) das
    pendencias fiscais que o usuario analisara separadamente no PVA.
    Nao modifica a previa nem presume valores.
    """
    dados = _dados(previa)
    rel = relatorio if relatorio is not None else preparar_exportacao_integral(previa)
    acoes: list[str] = []
    if not rel.get("estruturalmente_montado"):
        motivos = rel.get("motivos_estrutura") or []
        acoes.append(
            "Montagem integral ainda incompleta: "
            + ("; ".join(str(x) for x in motivos[:3])
               if motivos else "conferir blocos auxiliares G/H/K/1 e estrutura.")
        )
    try:
        cod_fin = obter_cod_fin_efd_confirmado(
            dados.get("confirmacoes_apuracao"),
            cnpj=str(dados.get("cnpj") or ""),
            competencia=str(dados.get("competencia") or ""),
        )
    except ValueError as exc:
        acoes.append(f"0000.COD_FIN invalido: {exc}")
    else:
        if cod_fin not in ("0", "1"):
            acoes.append(
                "Confirmar finalidade 0000.COD_FIN do periodo (original ou substituto), "
                "somente conforme a situacao real perante a SEFAZ."
            )
    # Mesma verificacao de cadastro exigida na gravacao do TXT, sem
    # aceitar 0005 de outro periodo nem inventar dados faltantes.
    from src.sped.gerador_xml_0005_pva import validar_0005_complementar
    cadastro = dados.get("cadastro_preliminar") or {}
    complementares = cadastro.get("dados_complementares") or {}
    try:
        faltantes_0005 = validar_0005_complementar(complementares)
    except (TypeError, ValueError) as exc:
        acoes.append(f"0005: dados complementares invalidos ({exc}).")
    else:
        if faltantes_0005:
            acoes.append(
                "Revisar o 0005 (cadastro complementar): "
                + ", ".join(str(x) for x in faltantes_0005[:8])
                + "."
            )
    return {
        "pode_gerar_txt_teste": not acoes,
        "acoes_para_exportar": acoes,
        "correcoes_cde_aplicadas": int(rel.get("correcoes_cde_aplicadas") or 0),
        "correcoes_cde_bloqueadas": int(rel.get("correcoes_cde_bloqueadas") or 0),
        "pendencias_fiscais_nao_bloqueiam_teste": int(rel.get("total_pendencias") or 0),
        "apto_transmitir": False,
    }


def formatar_requisitos_teste_pva(resumo: Mapping[str, object]) -> str:
    linhas = [
        "FISCALPRO - PREPARACAO PARA TESTE NO PVA (NAO TRANSMITIR)",
        f"Correcoes C/D reaproveitadas: {resumo['correcoes_cde_aplicadas']} "
        f"aplicadas / {resumo['correcoes_cde_bloqueadas']} bloqueadas.",
        f"Apontamentos tributarios para conferencia posterior: "
        f"{resumo['pendencias_fiscais_nao_bloqueiam_teste']}.",
    ]
    if resumo["acoes_para_exportar"]:
        linhas.extend((
            "",
            "ANTES DE GERAR O TXT DE TESTE, RESOLVER APENAS:",
            *(f"{i}. {acao}" for i, acao in
              enumerate(resumo["acoes_para_exportar"], 1)),
        ))
    else:
        linhas.append("Estrutura, COD_FIN e 0005 preparados para exportacao de teste.")
    linhas.extend((
        "",
        "Os apontamentos fiscais nao foram apagados nem homologados.",
        "Arquivo exclusivamente para diagnostico PVA. NAO ASSINAR/NÃO TRANSMITIR.",
    ))
    return "\n".join(linhas)



def diagnosticar_apuracoes_omitidas_txt(
    previa: object, linhas: list[str] | tuple[str, ...],
) -> dict[str, object]:
    """Compara a memoria da sessao ao TXT, sem importar nem criar impostos.

    A validacao do PVA pode atualizar a apuracao dentro do seu banco
    de trabalho. Este diagnostico descreve SOMENTE o TXT serializado.
    """
    dados = _dados(previa)
    contagem = Counter(
        linha.split("|")[1] for linha in linhas
        if isinstance(linha, str) and linha.startswith("|")
    )
    memoria = dados.get("confirmacoes_difal_por_uf") or {}
    ufs = memoria.get("ufs") or {} if isinstance(memoria, Mapping) else {}
    if not isinstance(ufs, Mapping):
        raise ValueError("Memoria DIFAL por UF invalida")
    qtd_e316_memoria = 0
    ufs_pendentes_e310 = 0
    for uf, item in ufs.items():
        if not isinstance(item, Mapping):
            raise ValueError(f"Memoria DIFAL da UF {uf} invalida")
        guias = item.get("e316") or []
        if not isinstance(guias, list):
            raise ValueError(f"Memoria E316 da UF {uf} invalida")
        qtd_e316_memoria += sum(
            isinstance(guia, Mapping) and guia.get("documentacao_validada") is True
            for guia in guias
        )
        if item.get("revisado") is not True:
            ufs_pendentes_e310 += 1
    itens_e110 = [str(linha) for linha in linhas if str(linha).startswith("|E110|")]
    campos_e110_vazios = sum(
        campo == ""
        for linha in itens_e110
        for campo in linha.split("|")[2:-1]
    )
    difal_omitidos = max(qtd_e316_memoria - contagem["E316"], 0)
    observacoes = [
        "CONFERENCIA DE EXPORTACAO: TXT x MEMORIA DA SESSAO (SOMENTE LEITURA)",
        f"C101 no TXT: {contagem['C101']}; E300: {contagem['E300']}; "
        f"E310: {contagem['E310']}; E316: {contagem['E316']}.",
        f"E316 documentados em memoria: {qtd_e316_memoria}. "
        f"Documentados nao exportados: {difal_omitidos}.",
        f"UFs sem revisao final do E310 na memoria: {ufs_pendentes_e310}.",
        f"E110 no TXT: {contagem['E110']}; "
        f"campos vazios nos E110: {campos_e110_vazios}; "
        f"E116 no TXT: {contagem['E116']}.",
    ]
    if difal_omitidos:
        observacoes.append(
            "Os E316 documentados nao foram apagados; o exportador so inclui "
            "E316 quando o E310 da UF esta completo e revisado. "
            "NAO reimporte as guias: confira as apuracoes E310 e as "
            "obrigacoes que faltam documentar."
        )
    if contagem["C101"] and not contagem["E300"]:
        observacoes.append(
            "ATENCAO: existe C101, mas nenhum E300/E310 no arquivo. "
            "Se o PVA exibir E310, sua apuracao nao foi serializada "
            "neste TXT; conferir o estado salvo dentro do PVA."
        )
    if itens_e110 and campos_e110_vazios:
        observacoes.append(
            "E110 parcial: o PVA pode preencher ou calcular campos em "
            "seu ambiente; nao inferir credito, saldos ou valores "
            "a recolher a partir do relatorio do PVA."
        )
    observacoes.append(
        "Nenhum lancamento foi criado. Nao assinar nem transmitir o TXT parcial."
    )
    return {
        "documentados_e316_memoria": qtd_e316_memoria,
        "e316_exportados": contagem["E316"],
        "e316_nao_exportados": difal_omitidos,
        "ufs_e310_pendentes": ufs_pendentes_e310,
        "e110_campos_vazios": campos_e110_vazios,
        "e116_exportados": contagem["E116"],
        "observacoes": observacoes,
    }


def salvar_txt_teste_pva(previa: object, destino: str | Path) -> tuple[Path, Path]:
    """Exporta SOMENTE a estrutura candidata para testar importacao no PVA.

    Um arquivo importavel no PVA nao e um arquivo fiscalmente correto:
    os campos sem evidencia permanecem vazios, e os erros do PVA devem
    orientar as correcoes. Nao libera assinatura nem transmissao.
    """
    caminho = Path(destino)
    if caminho.suffix.lower() != ".txt":
        raise ValueError("Arquivo de teste PVA deve ter extensao .txt")
    if not caminho.stem.upper().startswith("TESTE_PVA_NAO_TRANSMITIR_"):
        raise ValueError(
            "Por seguranca, use nome iniciado por TESTE_PVA_NAO_TRANSMITIR_"
        )
    relatorio = preparar_exportacao_integral(previa)
    montagem = diagnosticar_montagem_integrada(previa)
    linhas = list(montagem.get("_registros_candidatos_internos") or ())
    if not linhas:
        raise ValueError(
            "Estrutura integral ainda nao montada. Revise aplicabilidade "
            "B/G/H/K/1 e registros exigidos antes do teste no PVA."
        )
    # Antes de gravar o TXT de teste, bloquear erro de importacao basico
    # do PVA. Nao presumir COD_FIN=0 nem permitir o campo em branco.
    dados = _dados(previa)
    cod_fin = obter_cod_fin_efd_confirmado(
        dados.get("confirmacoes_apuracao"),
        cnpj=str(dados["cnpj"]),
        competencia=str(dados["competencia"]),
    )
    if cod_fin not in ("0", "1"):
        raise ValueError(
            "0000.COD_FIN nao confirmado: escolha 0 (original) ou 1 "
            "(substituto, com EFD anterior recepcionada no mesmo periodo) "
            "antes de gerar o TXT para o PVA."
        )
    campos_0000 = linhas[0].split("|")
    if len(campos_0000) < 5 or campos_0000[1] != "0000" or campos_0000[3] != cod_fin:
        raise ValueError("0000.COD_FIN do TXT diverge da finalidade confirmada.")
    # Verificacao obrigatoria do filho 0005 do registro 0001, antes de salvar.
    # Ausencia ou campos essenciais invalidos nunca deve chegar ao PVA.
    from src.sped.gerador_xml_0005_pva import validar_0005_complementar
    cadastro = dados.get("cadastro_preliminar") or {}
    complementares = cadastro.get("dados_complementares") or {}
    pendentes_0005 = validar_0005_complementar(complementares)
    linhas_0005 = [linha for linha in linhas if linha.startswith("|0005|")]
    if len(linhas_0005) != 1 or pendentes_0005:
        raise ValueError(
            "Registro 0005 obrigatorio ausente ou incompleto: "
            + ", ".join(pendentes_0005 or ["registro nao gerado"])
            + ". Importe o 0005 revisado do TXT PVA antes de exportar."
        )
    estrutural = diagnosticar_estrutura_efd(linhas)
    if estrutural["total_achados"]:
        raise ValueError(
            "Estrutura de blocos e totalizadores ainda tem "
            f"{estrutural['total_achados']} inconsistencia(s)."
        )
    if not all(
        isinstance(linha, str) and linha.startswith("|")
        and linha.endswith("|") and "\n" not in linha and "\r" not in linha
        for linha in linhas
    ):
        raise ValueError("Linhas do arquivo para PVA com formato invalido")
    # O manual da EFD utiliza ASCII/ISO-8859-1. Nao trocar caracteres
    # fiscais silenciosamente: se houver caractere incompatível, exigir
    # revisao do cadastro na origem.
    try:
        conteudo = ("\r\n".join(linhas) + "\r\n").encode("iso-8859-1")
    except UnicodeEncodeError as exc:
        raise ValueError(
            "Descricao com caracteres incompativeis com ISO-8859-1; "
            "revise o cadastro antes do teste no PVA."
        ) from exc

    apontamentos = [
        "FISCALPRO - ARQUIVO EXCLUSIVAMENTE PARA IMPORTACAO E TESTE NO PVA",
        f"CNPJ {relatorio['cnpj']} | {relatorio['competencia']} | UF {relatorio['uf']}",
        f"Linhas no TXT de teste: {len(linhas)}",
        f"Pendencias tecnicas (incluindo duplicidades): {relatorio['total_pendencias']}",
        "NAO ASSINAR. NAO TRANSMITIR. NENHUM CREDITO OU SALDO FOI HOMOLOGADO.",
        "Os campos incompletos permanecem em branco; resultado no PVA "
        "nao comprova correção tributaria.",
        "Importe, tente validar e salve o relatorio de erros e advertencias.",
        "PVA pode rejeitar o arquivo antes de qualquer validacao fiscal.",
        "",
        *diagnosticar_apuracoes_omitidas_txt(previa, linhas)["observacoes"],
        "",
        formatar_pre_validacao_integral(relatorio),
    ]
    anexo = caminho.with_name(caminho.stem + "_PENDENCIAS.txt")
    if anexo == caminho:
        raise ValueError("Arquivo de pendencias deve ter nome distinto do TXT")
    # O checklist fica FORA do TXT do PVA; comentarios dentro do SPED
    # invalidariam o formato exigido pelo programa.
    caminho.parent.mkdir(parents=True, exist_ok=True)
    anexo.write_text("\n".join(apontamentos) + "\n", encoding="utf-8")
    caminho.write_bytes(conteudo)
    return caminho, anexo


def salvar_txt_efd_definitiva(previa: object, destino: str | Path) -> Path:
    """Bloqueia gravacao de arquivo com aparencia de EFD valida."""
    relatorio = preparar_exportacao_integral(previa)
    raise ValueError(
        "TXT definitivo indisponivel: a validacao oficial de todos os "
        "registros, regras fiscais e completude documental ainda nao foi "
        "implementada. Pendencias na pre-validacao: "
        + str(relatorio["total_pendencias"])
        + ". Consulte Fechamento da exportacao."
    )
