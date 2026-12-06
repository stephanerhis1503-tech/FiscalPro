"""Auditoria retrospectiva, local e SOMENTE LEITURA de previas SPED XML.

Roda o motor C/D/E atual sobre a previa JSON salva, mesmo quando os XMLs
nao estao disponiveis para nova importacao. A memoria historica pode estar
desatualizada; nao substitui auditoria sobre XMLs, apuracao ou PVA.

Os dados de participantes/clientes nunca sao gravados em repositorio ou
enviados por esta rotina. O arquivo JSON permanece inalterado.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from pathlib import Path
import argparse
import json
import re

from src.sped.gerador_xml_auditoria_cde import auditar_registros_cde


def auditar_previa_historica(payload: Mapping[str, object]) -> dict[str, object]:
    """Separa apontamentos originais, documentos e reauditoria C/D/E."""
    if not isinstance(payload, Mapping) or payload.get("tipo") != "PREVIA_NAO_TRANSMITIR":
        raise ValueError("Selecione uma PREVIA_NAO_TRANSMITIR em formato JSON")
    if payload.get("apto_gerar_txt") is not False:
        raise ValueError("O arquivo nao possui a trava de seguranca da previa")
    cnpj = payload.get("cnpj")
    competencia = payload.get("competencia")
    uf = payload.get("uf")
    if not isinstance(cnpj, str) or not re.fullmatch(r"\d{14}", cnpj):
        raise ValueError("CNPJ da previa invalido")
    if not isinstance(competencia, str) or not re.fullmatch(r"(0[1-9]|1[0-2])/\d{4}", competencia):
        raise ValueError("Competencia da previa invalida")
    if not isinstance(uf, str) or not re.fullmatch(r"[A-Z]{2}", uf):
        raise ValueError("UF da previa invalida")

    documentos = payload.get("documentos") or []
    ctes = payload.get("transportes_d100") or []
    if not isinstance(documentos, list) or not isinstance(ctes, list):
        raise ValueError("Registros C100 e D100 devem ser listas")

    diagnostico = payload.get("diagnostico_fechamento") or {}
    if not isinstance(diagnostico, Mapping):
        raise ValueError("Diagnostico historico invalido")
    if diagnostico:
        if (
            str(diagnostico.get("cnpj_empresa") or "") != cnpj
            or str(diagnostico.get("competencia") or "") != competencia
            or str(diagnostico.get("uf") or "") != uf
        ):
            raise ValueError("Diagnostico de outro CNPJ, competencia ou UF")
    antigos = diagnostico.get("pendencias") or []
    if not isinstance(antigos, list):
        raise ValueError("Lista de pendencias historicas invalida")

    por_codigo: Counter[str] = Counter()
    por_situacao: Counter[str] = Counter()
    por_grupo: dict[str, dict[str, object]] = {}
    for item in antigos:
        if not isinstance(item, Mapping):
            raise ValueError("Pendencia historica invalida")
        codigo = str(item.get("codigo") or "SEM_CODIGO")
        situacao = str(item.get("criticidade") or "BLOQUEIO").upper()
        if situacao not in ("BLOQUEIO", "CONFERIR", "REVISAO", "AVISO"):
            raise ValueError("Criticidade de apontamento desconhecida")
        por_codigo[codigo] += 1
        por_situacao[situacao] += 1
        if codigo not in por_grupo:
            por_grupo[codigo] = {
                "codigo": codigo,
                "registro": str(item.get("registro") or ""),
                "situacao": situacao,
                "mensagem": str(item.get("mensagem") or ""),
                "proxima_acao": str(item.get("proxima_acao") or ""),
                "ocorrencias": 0,
            }
        por_grupo[codigo]["ocorrencias"] += 1

    nfes_data_pendente = []
    for doc in documentos:
        if not isinstance(doc, Mapping):
            raise ValueError("NF-e deve ser objeto")
        c100 = doc.get("c100") or {}
        if not isinstance(c100, Mapping):
            raise ValueError("C100 deve ser objeto")
        if str(c100.get("IND_OPER") or "") == "0" and not str(c100.get("DT_E_S") or "").strip():
            nfes_data_pendente.append({
                "chave": str(doc.get("chave") or c100.get("CHV_NFE") or ""),
                "numero": str(c100.get("NUM_DOC") or ""),
                "situacao_c100": str(c100.get("COD_SIT") or ""),
                "acao": "Comprovar data efetiva de entrada e situacao da NF-e.",
            })

    ctes_pendentes = []
    for doc in ctes:
        if not isinstance(doc, Mapping):
            raise ValueError("CT-e deve ser objeto")
        d100 = doc.get("d100") or {}
        if not isinstance(d100, Mapping):
            raise ValueError("D100 deve ser objeto")
        d190 = doc.get("d190") or []
        if not isinstance(d190, list):
            raise ValueError("D190 deve ser lista")
        pendencias = []
        if not str(d100.get("DT_A_P") or "").strip():
            pendencias.append("DATA_PRESTACAO_AQUISICAO")
        if not d190 or any(
            isinstance(grupo, Mapping) and any(
                not str(grupo.get(campo) or "").strip()
                or str(grupo.get(campo)).startswith("REVISAR")
                for campo in ("CST_ICMS", "VL_BC_ICMS", "VL_ICMS")
            ) for grupo in d190
        ):
            pendencias.append("TRIBUTACAO_D190")
        if pendencias:
            ctes_pendentes.append({
                "chave": str(doc.get("chave") or d100.get("CHV_CTE") or ""),
                "numero": str(d100.get("NUM_DOC") or ""),
                "pendencias": pendencias,
                "credito_icms_apropriado": False,
            })

    resumo = payload.get("resumo") or {}
    if not isinstance(resumo, Mapping):
        resumo = {}
    transportes = resumo.get("transportes_cte") or {}
    if not isinstance(transportes, Mapping):
        transportes = {}

    # Executa o motor NOVO sobre o JSON anterior. Ele reavalia os campos
    # gravados, mas NAO valida os XMLs originais nem confirma registros EFD.
    reauditoria = auditar_registros_cde(payload)
    # Separar as lacunas de campos do JSON antigo daquelas que exigem
    # avaliacao tributaria. Nenhuma ausencia e corrigida na previa historica.
    por_campo: Counter[str] = Counter()
    for item in reauditoria["achados"]:
        nome_campo = str(item.get("campo") or "GERAL")
        por_campo[f"{item['registro']}.{nome_campo}"] += 1
    # Na versao atual os tres campos D100 podem ser extraidos diretamente
    # de tpCTe/cMunIni/cMunFim do XML, se realmente presentes. O C190 pode
    # registrar reducao 0 somente em CST sem reducao, sob regras validadas.
    # A ausencia no JSON antigo NAO prova ausencia nos XMLs.
    candidatos_reprocessamento = frozenset((
        "C190.VL_RED_BC", "D100.TP_CTE",
        "D100.COD_MUN_ORIG", "D100.COD_MUN_DEST",
    ))
    tributacao_d190 = frozenset((
        "D190.CST_ICMS", "D190.VL_BC_ICMS",
        "D190.VL_ICMS", "D190.VL_RED_BC",
    ))
    qtd_verificar_novo_motor = sum(
        por_campo[campo] for campo in candidatos_reprocessamento
    )
    qtd_tributacao_d190 = sum(por_campo[campo] for campo in tributacao_d190)
    qtd_apuracao_e110 = sum(
        qtd for campo, qtd in por_campo.items() if campo.startswith("E110.")
    )
    return {
        "tipo": "AUDITORIA_PREVIA_HISTORICA_NAO_TRANSMITIR",
        "cnpj": cnpj, "competencia": competencia, "uf": uf,
        "documentos_nfe": len(documentos),
        "documentos_cte": len(ctes),
        "apontamentos_historicos": len(antigos),
        "bloqueios_historicos": por_situacao["BLOQUEIO"],
        "conferencias_historicas": len(antigos) - por_situacao["BLOQUEIO"],
        "bloqueios_declarados_no_json": diagnostico.get("qtd_bloqueios"),
        "codigos_distintos": len(por_codigo),
        "por_codigo": dict(sorted(por_codigo.items())),
        "resumo_por_codigo": sorted(
            por_grupo.values(), key=lambda x: (
                0 if x["situacao"] == "BLOQUEIO" else 1,
                -x["ocorrencias"], x["codigo"],
            ),
        ),
        "nfes_entrada_sem_data": nfes_data_pendente,
        "ctes_com_campos_pendentes": ctes_pendentes,
        "referencias_nf_fora_lote": len(resumo.get("nfe_referenciadas_fora_lote") or []),
        "nfes_sem_cte_no_lote": len(transportes.get("nfes_sem_cte_correspondente_no_lote") or []),
        "reauditoria_cde": {
            "total_achados": reauditoria["total_achados"],
            "bloqueios": reauditoria["bloqueios"],
            "revisoes": reauditoria["para_revisar"],
            "por_registro": reauditoria["por_registro"],
            "por_campo": dict(sorted(por_campo.items())),
            "qtd_verificar_reprocessamento_xml": qtd_verificar_novo_motor,
            "qtd_tributacao_d190_a_revisar": qtd_tributacao_d190,
            "qtd_e110_a_documentar": qtd_apuracao_e110,
            "achados": reauditoria["achados"],
        },
        "base": "JSON_HISTORICO_NAO_XML",
        "reprocessamento_xml_recomendado": bool(qtd_verificar_novo_motor),
        "reducoes_base_sem_credito_presumido": True,
        "xmls_reprocessados": False,
        "pva_executado": False,
        "apto_pva": False,
        "apto_transmitir": False,
    }


def auditar_arquivo_previa_historica(arquivo: str | Path) -> dict[str, object]:
    """Abre apenas o arquivo local, sem modificar, enviar nem salvar copia."""
    caminho = Path(arquivo)
    if caminho.stat().st_size > 12 * 1024 * 1024:
        raise ValueError("Previa maior que o limite de seguranca de 12 MB")
    dados = json.loads(caminho.read_text(encoding="utf-8-sig"))
    if not isinstance(dados, dict):
        raise ValueError("Previa JSON nao e objeto")
    return auditar_previa_historica(dados)


def formatar_auditoria_previa_historica(relatorio: Mapping[str, object]) -> str:
    """Relatorio sem nomes de clientes; chaves fiscais aparecem localmente."""
    linhas = [
        "AUDITORIA RETROSPECTIVA DE PREVIA JSON - NAO TRANSMITIR",
        f"CNPJ {relatorio['cnpj']} | {relatorio['competencia']} | UF {relatorio['uf']}",
        "Origem: JSON historico. XMLs NAO foram reprocessados.",
        f"NF-e: {relatorio['documentos_nfe']} | CT-e: {relatorio['documentos_cte']}",
        f"Apontamentos originais: {relatorio['apontamentos_historicos']}",
        f"  Bloqueios: {relatorio['bloqueios_historicos']} | "
        f"Conferencias: {relatorio['conferencias_historicas']}",
        f"Codigos distintos: {relatorio['codigos_distintos']}",
        f"Auditoria C/D/E atual: {relatorio['reauditoria_cde']['bloqueios']} bloqueios, "
        f"{relatorio['reauditoria_cde']['revisoes']} revisoes",
        "",
        "APONTAMENTOS HISTORICOS AGRUPADOS:",
    ]
    for item in relatorio["resumo_por_codigo"]:
        linhas.append(
            f"- [{item['situacao']}] {item['codigo']} ({item['ocorrencias']} ocorrencia(s))"
            f" | {item['registro']}: {item['mensagem']}"
        )
        linhas.append("  Acao: " + str(item["proxima_acao"]))
    linhas += ["", "DOCUMENTOS QUE PRECISAM DE CONFIRMACAO:"]
    for item in relatorio["nfes_entrada_sem_data"]:
        linhas.append(
            f"- NF-e {item['numero']} ({item['chave']}): data de entrada nao confirmada"
        )
    for item in relatorio["ctes_com_campos_pendentes"]:
        linhas.append(
            f"- CT-e {item['numero']} ({item['chave']}): " + ", ".join(item["pendencias"])
        )
    linhas += [
        "",
        f"NF-e referenciadas fora do lote: {relatorio['referencias_nf_fora_lote']} "
        "(revisar contexto, nao considerar erro automaticamente)",
        f"NF-e sem CT-e no lote: {relatorio['nfes_sem_cte_no_lote']} "
        "(conferir modalidade do frete, nao considerar erro automaticamente)",
        "",
        "AUDITORIA ATUAL POR REGISTRO:",
    ]
    for registro, total in relatorio["reauditoria_cde"]["por_registro"].items():
        linhas.append(f"- {registro}: {total} apontamento(s)")
    campos = relatorio["reauditoria_cde"]["por_campo"]
    linhas += [
        "",
        "POR CAMPO - ORIGEM DO BLOQUEIO:",
    ]
    for campo, total in sorted(campos.items()):
        linhas.append(f"- {campo}: {total} ocorrencia(s)")
    linhas += [
        "",
        "SEPARACAO OPERACIONAL DOS APONTAMENTOS:",
        "- Campos presentes apenas como lacuna no JSON antigo, a conferir "
        "reprocessando XMLs: "
        f"{relatorio['reauditoria_cde']['qtd_verificar_reprocessamento_xml']}.",
        "- Tributacao e reducao de base D190 ainda a revisar: "
        f"{relatorio['reauditoria_cde']['qtd_tributacao_d190_a_revisar']}.",
        "- Campos E110 aguardando evidencias: "
        f"{relatorio['reauditoria_cde']['qtd_e110_a_documentar']}.",
        "ATENCAO: essas categorias sao tarefas tecnicas; nao significam "
        "bloqueios removidos ou creditos apropriados.",
        "",
        "PROXIMAS ACOES:",
        "1. Reprocessar os MESMOS XMLs na versao atual e comparar campos "
        "D100 e C190. Nao completar dados ausentes de memoria.",
        "2. Classificar CST/CFOP/base/ICMS do D190 pelo enfoque do tomador, "
        "com suporte tributario e documental, sem inferir credito.",
        "3. Conferir VL_RED_BC conforme CST, sem preencher zero em toda prestacao.",
        "4. Completar os campos do E110 somente com memorias e referencias "
        "de apuracao.",
        "5. Somente depois revisar Blocos G/H/K/1, totalizadores e PVA.",
        "",
        "Diagnostico parcial: nao verifica completude de XMLs, creditos, "
        "apuracoes ou validacao oficial.",
        "A memoria historica nao substitui nova conferencia de fontes nem PVA.",
    ]
    return "\n".join(linhas)


def main() -> int:
    parser = argparse.ArgumentParser(description="Auditar uma previa JSON local sem transmitir EFD")
    parser.add_argument("arquivo", help="Arquivo PREVIA_SPED_*.json")
    args = parser.parse_args()
    relatorio = auditar_arquivo_previa_historica(args.arquivo)
    print(formatar_auditoria_previa_historica(relatorio))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
