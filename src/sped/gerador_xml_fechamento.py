"""Diagnostico de pre-fechamento EFD ICMS/IPI a partir de previa XML.

Nao monta TXT nem marca apuracao como valida sem dados contabeis.
Usa categorias de pendencia para indicar os proximos passos no FiscalPro.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Mapping
import re

from src.sped.gerador_xml_apuracao import ConferenciaICMS
from src.sped.gerador_xml_previa import PreviaSpedXML
from src.sped.gerador_xml_cancelamento_cte import aplicar_cancelamentos_cte


@dataclass(frozen=True)
class PendenciaEFD:
    codigo: str
    registro: str
    mensagem: str
    proxima_acao: str
    criticidade: str = "BLOQUEIO"
    chave: str = ""


@dataclass
class DiagnosticoPreFechamento:
    cnpj_empresa: str
    competencia: str
    uf: str
    documentos_nfe: int
    documentos_cte: int
    pendencias: list[PendenciaEFD] = field(default_factory=list)
    blocos_conferidos: dict[str, str] = field(default_factory=dict)

    @property
    def qtd_bloqueios(self) -> int:
        return sum(x.criticidade == "BLOQUEIO" for x in self.pendencias)

    @property
    def pronto_para_txt(self) -> bool:
        # A trilha de XML nao executa fechamento integral ou PVA.
        return False

    def como_dict(self) -> dict:
        return {
            "cnpj_empresa": self.cnpj_empresa,
            "competencia": self.competencia,
            "uf": self.uf,
            "documentos_nfe": self.documentos_nfe,
            "documentos_cte": self.documentos_cte,
            "qtd_bloqueios": self.qtd_bloqueios,
            "pronto_para_txt": self.pronto_para_txt,
            "blocos_conferidos": self.blocos_conferidos,
            "pendencias": [asdict(p) for p in self.pendencias],
        }


def diagnosticar_pre_fechamento(
    previa: PreviaSpedXML,
    cadastro_efd: Mapping[str, str] | None = None,
    apuracao_icms: ConferenciaICMS | None = None,
    *,
    conciliacao_documental_confirmada: bool = False,
    catalogo_produtos_conferido: bool = False,
    aplicabilidade_blocos_conferida: bool = False,
    blocos_com_escrituracao_pendente: tuple[str, ...] = (),
) -> DiagnosticoPreFechamento:
    """Aponta lacunas concretas de XMLs e dos cadastros/documentacao.

    Nao infere dados cadastrais de tomador ou consumidor.
    Nao assume credito, preenchimento de H/K, DIFAL ou imposto a pagar.
    """
    d = DiagnosticoPreFechamento(
        cnpj_empresa=previa.cnpj,
        competencia=previa.competencia,
        uf=previa.uf,
        documentos_nfe=len(previa.documentos),
        documentos_cte=len(previa.transportes_d100),
    )
    cadastro = dict(cadastro_efd or {})

    def incluir(
        codigo: str, registro: str, mensagem: str, acao: str,
        criticidade: str = "BLOQUEIO", chave: str = "",
    ) -> None:
        d.pendencias.append(PendenciaEFD(codigo, registro, mensagem, acao, criticidade, chave))

    # Os registros 0000 e 0100 nao podem ser reconstruidos dos XMLs.
    obrigatorios = {
        "razao_social": ("0000", "Razao social do estabelecimento"),
        "ie": ("0000", "Inscricao estadual da filial"),
        "codigo_municipio": ("0000", "Municipio IBGE da filial"),
        "perfil_efd": ("0000", "Perfil de entrega definido pela SEFAZ"),
        "ind_ativ": ("0000", "Indicador de atividade do estabelecimento"),
        "nome_contador": ("0100", "Nome do contabilista"),
        "cpf_contador": ("0100", "CPF do contabilista"),
        "crc_contador": ("0100", "CRC do contabilista"),
    }
    for campo, (reg, titulo) in obrigatorios.items():
        if not str(cadastro.get(campo, "")).strip():
            incluir(
                "CAD_" + campo.upper(), reg, f"{titulo} nao informado",
                "Conferir cadastro do estabelecimento ou contabilista e informar dado validado.",
            )
    codigo = str(cadastro.get("codigo_municipio", "")).strip()
    if codigo and not re.fullmatch(r"\d{7}", codigo):
        incluir("CAD_MUNICIPIO_INVALIDO", "0000", "Codigo de municipio nao tem 7 digitos",
                "Informar codigo oficial IBGE de 7 digitos.")
    perfil = str(cadastro.get("perfil_efd", "")).strip().upper()
    if perfil and perfil not in {"A", "B", "C"}:
        incluir("CAD_PERFIL_INVALIDO", "0000", "Perfil EFD invalido",
                "Conferir perfil A/B/C autorizado para a inscricao estadual.")
    atividade = str(cadastro.get("ind_ativ", "")).strip()
    if atividade and atividade not in {"0", "1"}:
        incluir("CAD_ATIVIDADE_INVALIDA", "0000", "IND_ATIV precisa ser 0 ou 1",
                "Conferir indicador industrial/equiparado ou outras atividades.")
    d.blocos_conferidos["0"] = (
        "PENDENTE" if any(x.registro in {"0000", "0100"} for x in d.pendencias) else "CADASTRO_INFORMADO_NAO_VALIDADO"
    )

    if not previa.inventario.documentos:
        incluir("SEM_DOCUMENTOS", "C/D", "Nenhum XML aproveitavel no lote",
                "Reimportar XMLs de entrada, saida e transporte.")
    for doc in previa.inventario.documentos:
        if doc.situacao != "AUTORIZADA":
            incluir("DOCUMENTO_STATUS", "C100/D100", f"Documento em situacao {doc.situacao}",
                    "Analisar protocolo, eventos e situacao fiscal.", chave=doc.chave)
        if doc.direcao == "ENTRADA" and doc.modelo in {"55", "65"} and not doc.data_entrada_efetiva:
            incluir("ENTRADA_SEM_DATA", "C100", "Dia efetivo da entrada nao confirmado",
                    "Informar a data de entrada na filial (DT_E_S).", chave=doc.chave)

    if previa.inventario.duplicados:
        incluir("XMLS_DUPLICADOS", "C/D", f"{len(previa.inventario.duplicados)} XML(s) repetido(s)",
                "Revisar chaves duplicadas e divergencia de conteudo.", "CONFERIR")

    # Participantes e produtos: os dados dos fornecedores e clientes podem
    # estar incompletos e os codigos dos XMLs nao sao os codigos internos.
    if any(not p.get("NOME") or not p.get("COD_MUN") for p in previa.participantes_0150):
        incluir("PARTICIPANTES_PENDENTES", "0150", "Participantes com nome ou municipio a conferir",
                "Completar cadastro conforme documentacao e regras do registro.")
    if not catalogo_produtos_conferido:
        info_catalogo = previa.diagnostico_catalogo
        tipos_pendentes = info_catalogo.get("qtd_tipos_pendentes")
        unidades_pendentes = info_catalogo.get("unidades_0190_descricao_pendente", [])
        if (
            info_catalogo.get("codigo_interno_conciliado") is True
            and info_catalogo.get("qtd_produtos_nao_conciliados_olist") == 0
        ):
            mensagem_catalogo = (
                "18 SKUs e codigos internos conciliados com Olist compartilhado; "
                "validacao fiscal do catalogo ainda pendente"
            )
            proxima_acao_catalogo = (
                "Conferir a adequacao do cadastro 0200 ao SPED, classificacao fiscal "
                "NCM/CEST e demais obrigacoes antes de homologar; sem alterar XMLs."
            )
        elif tipos_pendentes == 0:
            if unidades_pendentes:
                mensagem_catalogo = (
                    "TIPO_ITEM confirmado; descricao 0190 e codigos internos "
                    "pendentes de conferencia"
                )
                proxima_acao_catalogo = (
                    "Confirmar descricoes das unidades "
                    + ", ".join(unidades_pendentes)
                    + "; depois conciliar COD_ITEM do XML com cadastro interno, NCM/CEST e estoque."
                )
            else:
                mensagem_catalogo = (
                    "TIPO_ITEM e descricoes 0190 confirmados; "
                    "catalogo interno ainda nao conciliado"
                )
                proxima_acao_catalogo = (
                    "Conferir se COD_ITEM da NF-e equivale ao codigo interno do "
                    "estoque da filial; validar NCM/CEST e demais dados do 0200."
                )
        else:
            mensagem_catalogo = "Codigos de produtos, unidades e tipo de item ainda nao homologados"
            proxima_acao_catalogo = "Conciliar codigos das NF-e com cadastro interno e conferir NCM, unidade e TIPO_ITEM."
        incluir("CATALOGO_NAO_CONFERIDO", "0190/0200",
                mensagem_catalogo, proxima_acao_catalogo)
    if any(not p.get("COD_ITEM") or not p.get("COD_NCM") for p in previa.produtos_0200):
        incluir("PRODUTOS_INCOMPLETOS", "0200", "Produto sem codigo interno ou NCM",
                "Conferir ficha tributaria e cadastro de estoque.")
    d.blocos_conferidos["C"] = "PREVIA_NAO_VALIDADA"

    cancelados_cte: set[str] = set()
    if getattr(previa, "cancelamentos_cte_documentados", {}):
        _, cancelamentos = aplicar_cancelamentos_cte({
            "cnpj": previa.cnpj, "competencia": previa.competencia,
            "transportes_d100": [asdict(doc) for doc in previa.transportes_d100],
            "cancelamentos_cte_documentados": previa.cancelamentos_cte_documentados,
        })
        cancelados_cte = {item["chave"] for item in cancelamentos["aplicadas"]}
    for doc in previa.transportes_d100:
        if doc.chave in cancelados_cte:
            continue
        if not doc.d100.get("DT_A_P"):
            incluir("CTE_SEM_DATA", "D100",
                    "Data de aquisicao/prestacao do CT-e nao confirmada",
                    "Conferir data aplicavel para o campo DT_A_P.", chave=doc.chave)
        if doc.tratamento_credito == "NAO_CLASSIFICADO":
            incluir("CTE_CREDITO_NAO_CLASSIFICADO", "D100/D190",
                    "Tratamento do ICMS do CT-e ainda nao classificado",
                    "Confirmar se a prestacao gera ou nao credito na escrituracao do tomador.",
                    chave=doc.chave)
        elif doc.tratamento_credito == "CREDITO_A_CONFERIR":
            incluir("CTE_CREDITO_EM_ANALISE", "D100/D190",
                    "Possivel credito do ICMS do CT-e ainda sem comprovacao",
                    "Conferir direito, base, valor do credito e tratamento fiscal antes da EFD.",
                    chave=doc.chave)
    d.blocos_conferidos["D"] = "PREVIA_NAO_VALIDADA" if previa.transportes_d100 else "SEM_CTE_NA_PREVIA"

    conc = previa.conciliacao_cte
    faltantes = conc.get("nfes_sem_cte_correspondente_no_lote", [])
    if faltantes:
        incluir("NFE_SEM_CTE", "C/D", f"{len(faltantes)} NF-e de saida sem CT-e vinculado no lote",
                "Confirmar modalidade do frete e se existe CT-e de outro arquivo/competencia.",
                "CONFERIR")
    if not conciliacao_documental_confirmada:
        incluir("CONCILIACAO_PENDENTE", "C/D",
                "Completude das NF-e, referencias e documentos de transporte nao confirmada",
                "Conferir arquivo da operadora logistica, eventos, devolucoes e notas referenciadas.")

    if apuracao_icms is None or apuracao_icms.situacao != "MEMORIA_CONFERIDA":
        campos = ", ".join(apuracao_icms.campos_pendentes) if apuracao_icms else "E110 completo"
        incluir("ICMS_SEM_APURACAO", "E110",
                "Apuracao do ICMS ainda nao concluida",
                f"Completar campos documentados, incluindo ajustes e creditos: {campos}.")
    # Mesmo E110 em memoria nao substitui E111/E116, outros blocos ou PVA.
    incluir("DEMAIS_REGISTROS", "E/1/9",
            "Registros de fechamento e ajustes ainda nao produzidos",
            "Montar e conciliar E110/E111/E116 e encerramentos conforme obrigatoriedade.")
    d.blocos_conferidos["E"] = "PENDENTE"

    if not aplicabilidade_blocos_conferida:
        incluir("BLOCOS_APLICABILIDADE", "B/G/H/K/1",
                "Inventario, CIAP, estoque, producao e outros registros dependem de enquadramento",
                "Determinar aplicabilidade por estabelecimento, perfil e periodo.")
    for bloco in blocos_com_escrituracao_pendente:
        if bloco not in {"B", "G", "H", "K", "1"}:
            raise ValueError("Bloco de escrituração pendente desconhecido")
        incluir("BLOCO_A_ESCRITURAR_" + bloco, bloco,
                f"Bloco {bloco} exige escrituracao de registros especificos ainda nao produzidos",
                "Importar dados auxiliares do bloco, conferir obrigatoriedade e gerar registros completos.")
    incluir("PVA_PENDENTE", "Geral", "Arquivo completo nao gerado nem validado no PVA",
            "Liberar somente apos gerar a EFD integral e corrigir erros de validacao.")
    return d

