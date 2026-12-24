"""Retomar conferencias de um gerador SPED XML sem perder zeros explicitos.

Importa apenas cadastro, datas de aquisicao e valores declarados. Nao
confia em totais de uma previa anterior e sempre relê os XMLs selecionados.
Nao modifica EFD, TXT, credenciais, banco de dados ou os proprios XMLs.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
import json
import re

from src.sped.gerador_xml_apuracao import ConfirmacoesICMSXML
from src.sped.gerador_xml_cadastro import CadastroEFDPreliminar, UFS_BR
from src.sped.gerador_xml_cte import TRATAMENTOS_CREDITO_CTE
from src.sped.gerador_xml_credito_cte import CUSTEIO_FRETE_CTE
from src.sped.gerador_xml_e111_e116 import preparar_e111_e116
from src.sped.gerador_xml_aplicabilidade_blocos import analisar_aplicabilidade_blocos
from src.sped.gerador_xml_e300_e310_e316 import preparar_e300_e310_e316
from src.sped.gerador_xml_correcoes_cde import validar_correcoes_cde
from src.sped.gerador_xml_reaproveitar_0200 import validar_reaproveitamento_0200
from src.sped.gerador_xml_cancelamento_cte import validar_cancelamentos_cte


@dataclass
class EstadoTesteXML:
    cnpj: str
    competencia: str
    uf: str
    datas_entrada: dict[str, str]
    classificacoes_credito_cte: dict[str, str]
    custeio_frete_cte_declarado: dict[str, str]
    tipos_item_confirmados: dict[str, dict[str, str]]
    reaproveitamento_0200: dict[str, object]
    descricoes_unidades_confirmadas: dict[str, str]
    conferencia_catalogo_olist: dict[str, object]
    confirmacoes_bloco_e: dict[str, object]
    confirmacoes_aplicabilidade: dict[str, object]
    confirmacoes_difal_por_uf: dict[str, object]
    correcoes_cde_documentadas: dict[str, object]
    confirmacoes: ConfirmacoesICMSXML
    cadastro: CadastroEFDPreliminar | None
    formato_origem: str
    cancelamentos_cte_documentados: dict[str, object] = field(default_factory=dict)


def _data_do_sped(texto: str) -> str:
    """Aceita apenas datas fechadas, sem inferir datas de emissao."""
    data = datetime.strptime(texto, "%d%m%Y" if re.fullmatch(r"\d{8}", texto) else "%d/%m/%Y")
    return data.strftime("%d/%m/%Y")


def carregar_estado_teste(arquivo: str | Path) -> EstadoTesteXML:
    caminho = Path(arquivo)
    if caminho.stat().st_size > 12 * 1024 * 1024:
        raise ValueError("Arquivo de retomada muito grande (limite 12 MB)")
    payload = json.loads(caminho.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Arquivo JSON invalido: esperado objeto")
    tipo = payload.get("tipo")
    if tipo not in {"SESSAO_GERADOR_SPED_XML", "PREVIA_NAO_TRANSMITIR"}:
        raise ValueError("Selecione um arquivo de sessao ou uma previa do gerador XML")
    cnpj = re.sub(r"\D", "", str(payload.get("cnpj", "")))
    competencia = str(payload.get("competencia", "")).strip()
    uf = str(payload.get("uf", "")).strip().upper()
    if not re.fullmatch(r"\d{14}", cnpj):
        raise ValueError("CNPJ invalido na sessao")
    if not re.fullmatch(r"(0[1-9]|1[0-2])/\d{4}", competencia):
        raise ValueError("Competencia invalida na sessao")
    if uf not in UFS_BR:
        raise ValueError("UF invalida na sessao")

    cadastro = None
    dados_cadastro = payload.get("cadastro_preliminar")
    if dados_cadastro:
        if not isinstance(dados_cadastro, dict):
            raise ValueError("Cadastro preliminar invalido")
        cadastro = CadastroEFDPreliminar.de_dict(dados_cadastro)
        if (cadastro.cnpj_empresa, cadastro.competencia, cadastro.uf) != (cnpj, competencia, uf):
            raise ValueError("Cadastro pertence a outra empresa, competencia ou UF")

    confirmacoes = ConfirmacoesICMSXML(cnpj, competencia)
    dados_confirmados = payload.get("confirmacoes_apuracao") or {}
    if not isinstance(dados_confirmados, dict):
        raise ValueError("Confirmacoes de ICMS invalidas")
    if dados_confirmados:
        if re.sub(r"\D", "", str(dados_confirmados.get("cnpj_empresa", cnpj))) != cnpj:
            raise ValueError("Confirmacao de ICMS pertence a outro estabelecimento")
        if str(dados_confirmados.get("competencia", competencia)) != competencia:
            raise ValueError("Confirmacao de ICMS pertence a outra competencia")
        saldo = dados_confirmados.get("saldo_credor_anterior_informado")
        if saldo is not None:
            confirmacoes.informar_saldo_credor_anterior(saldo)
        chaves = dados_confirmados.get("creditos_transferencia_por_chave") or {}
        if not isinstance(chaves, dict):
            raise ValueError("Creditos de transferencia precisam ser por chave NF-e")
        for chave, valor in chaves.items():
            confirmacoes.informar_credito_transferencia(str(chave), valor)
        documentados = dados_confirmados.get("campos_e110_documentados") or {}
        if not isinstance(documentados, dict):
            raise ValueError("Comprovacoes E110 precisam ser objeto por campo")
        for campo, item in documentados.items():
            if not isinstance(item, dict) or set(item) != {"valor", "referencia"}:
                raise ValueError("Comprovacao E110 exige valor e referencia")
            confirmacoes.informar_campo_e110_documentado(
                campo, item["valor"], item["referencia"],
            )
        # Preservar reconciliacoes documentais por competencia, sem aceitar
        # sinalizadores soltos que possam vir de uma previa antiga adulterada.
        for campo, tipo_revisao in (
            ("revisao_transferencia_credito", "TRANSFERENCIA"),
            ("conciliacao_documental", "DOCUMENTOS"),
        ):
            evidencia = dados_confirmados.get(campo)
            if evidencia is None:
                continue
            if not isinstance(evidencia, dict) or set(evidencia) != {"confirmado", "referencia"}:
                raise ValueError(f"{campo}: declaracao precisa de confirmacao e referencia")
            if evidencia["confirmado"] is not True:
                raise ValueError(f"{campo}: revisao nao confirmada")
            if dados_confirmados.get("origem") != "DECLARADO_PELO_USUARIO":
                raise ValueError(f"{campo}: origem documental invalida")
            confirmacoes.documentar_conciliacao_e110(tipo_revisao, evidencia["referencia"])
        finalidade = dados_confirmados.get("cod_fin_efd")
        if finalidade is not None:
            if dados_confirmados.get("origem_cod_fin_efd") != "DECLARADO_PELO_USUARIO":
                raise ValueError("Finalidade da EFD sem confirmacao explicita")
            confirmacoes.confirmar_finalidade_efd(
                finalidade,
                efd_anterior_recepcionada=dados_confirmados.get(
                    "efd_anterior_recepcionada", False,
                ),
            )

    confirmacoes_bloco_e = payload.get("confirmacoes_bloco_e") or {}
    if not isinstance(confirmacoes_bloco_e, dict):
        raise ValueError("Declaracoes de Bloco E invalidas")
    # Revalidar identidade e todos os itens antes de recuperar a sessao.
    preparar_e111_e116(
        confirmacoes=confirmacoes_bloco_e, registro_e110={},
        cnpj=cnpj, competencia=competencia,
    )

    confirmacoes_aplicabilidade = payload.get("confirmacoes_aplicabilidade") or {}
    analisar_aplicabilidade_blocos(
        cnpj=cnpj, competencia=competencia, uf=uf,
        declaracoes=confirmacoes_aplicabilidade,
    )

    confirmacoes_difal_por_uf = payload.get("confirmacoes_difal_por_uf") or {}
    preparar_e300_e310_e316(
        cnpj=cnpj, competencia=competencia, uf_origem=uf,
        declaracoes=confirmacoes_difal_por_uf,
    )

    correcoes_cde_documentadas = validar_correcoes_cde(
        cnpj=cnpj, competencia=competencia,
        declaracoes=payload.get("correcoes_cde_documentadas"),
    )
    cancelamentos_cte_documentados = validar_cancelamentos_cte(
        cnpj=cnpj, competencia=competencia,
        declaracoes=payload.get("cancelamentos_cte_documentados"),
    )

    classificacoes_credito_cte: dict[str, str] = {}
    tratamentos = payload.get("classificacoes_credito_cte") or {}
    if not isinstance(tratamentos, dict):
        raise ValueError("Classificacoes CT-e devem ser por chave")
    for chave, classe in tratamentos.items():
        if not re.fullmatch(r"\d{44}", str(chave)):
            raise ValueError("Chave CT-e invalida na classificacao")
        if classe not in TRATAMENTOS_CREDITO_CTE:
            raise ValueError("Classificacao CT-e invalida")
        if classe != "NAO_CLASSIFICADO":
            classificacoes_credito_cte[str(chave)] = classe

    custeio_frete_cte_declarado: dict[str, str] = {}
    custeios = payload.get("custeio_frete_cte_declarado") or {}
    if not isinstance(custeios, dict):
        raise ValueError("Declaracoes de custeio CT-e devem ser por chave")
    for chave, custeio in custeios.items():
        if not re.fullmatch(r"\d{44}", str(chave)) or custeio not in CUSTEIO_FRETE_CTE:
            raise ValueError("Custeio de CT-e invalido")
        if custeio != "NAO_INFORMADO":
            custeio_frete_cte_declarado[str(chave)] = custeio

    tipos_item_confirmados: dict[str, dict[str, str]] = {}
    classificacoes = payload.get("tipos_item_confirmados") or {}
    if not isinstance(classificacoes, dict):
        raise ValueError("TIPO_ITEM deve ser um mapa por chave NF-e")
    for chave_nf, codigos in classificacoes.items():
        if not re.fullmatch(r"\d{44}", str(chave_nf)) or not isinstance(codigos, dict):
            raise ValueError("Chave NF-e ou lista de produtos da classificacao invalida")
        if not codigos:
            raise ValueError("Lista de produtos confirmados nao pode ser vazia")
        for cod_item, tipo in codigos.items():
            if not isinstance(cod_item, str) or not cod_item.strip() or tipo != "00":
                raise ValueError("A confirmacao aceita somente mercadoria para revenda (00)")
        tipos_item_confirmados[str(chave_nf)] = dict(codigos)

    reaproveitamento_0200 = validar_reaproveitamento_0200(
        payload.get("reaproveitamento_0200"),
        cnpj=cnpj, competencia=competencia, uf=uf,
    )

    descricoes_unidades_confirmadas: dict[str, str] = {}
    descricao_registros = payload.get("descricoes_unidades_confirmadas") or {}
    if not isinstance(descricao_registros, dict):
        raise ValueError("Descricoes de unidades 0190 invalidas")
    for unidade, descricao in descricao_registros.items():
        if not isinstance(unidade, str) or not unidade.strip():
            raise ValueError("Codigo da unidade 0190 invalido")
        if (not isinstance(descricao, str) or not descricao.strip()
                or descricao.strip().upper() == "REVISAR" or len(descricao.strip()) > 255):
            raise ValueError("Descricao da unidade 0190 invalida")
        descricoes_unidades_confirmadas[unidade] = descricao.strip()

    conferencia_catalogo_olist = payload.get("conferencia_catalogo_olist") or {}
    if not isinstance(conferencia_catalogo_olist, dict):
        raise ValueError("Evidencia de catalogo Olist deve ser objeto")
    if conferencia_catalogo_olist:
        if conferencia_catalogo_olist.get("cnpj_estabelecimento") != cnpj:
            raise ValueError("Evidencia Olist pertence a outro estabelecimento")
        if conferencia_catalogo_olist.get("origem") != "OLIST_ERP_COMPARTILHADO":
            raise ValueError("Origem de evidencia Olist desconhecida")
        if conferencia_catalogo_olist.get("filial_utiliza_mesmos_skus") is not True:
            raise ValueError("Evidencia exige declaracao explicita de SKUs compartilhados")
        if not isinstance(conferencia_catalogo_olist.get("itens"), dict):
            raise ValueError("Itens de evidencia Olist invalidos")

    datas: dict[str, str] = {}
    informadas = payload.get("datas_entrada") or {}
    if not isinstance(informadas, dict):
        raise ValueError("Datas de entrada invalidas")
    for chave, valor in informadas.items():
        if not re.fullmatch(r"\d{44}", str(chave)):
            raise ValueError("Chave de documento com data invalida")
        datas[str(chave)] = _data_do_sped(str(valor))

    if tipo == "PREVIA_NAO_TRANSMITIR":
        # Dados dos documentos sao so prova de datas ja informadas; nunca
        # importamos valores de impostos ou registros C/D da previa antiga.
        documentos = payload.get("documentos") or []
        transportes = payload.get("transportes_d100") or []
        if not isinstance(documentos, list) or not isinstance(transportes, list):
            raise ValueError("Documentos da previa invalidos")
        for item in documentos:
            reg = item.get("c100", {}) if isinstance(item, dict) else {}
            if not isinstance(reg, dict) or reg.get("IND_OPER") != "0":
                continue
            chave = reg.get("CHV_NFE", "")
            data = reg.get("DT_E_S", "")
            if re.fullmatch(r"\d{44}", str(chave)) and data:
                datas[str(chave)] = _data_do_sped(str(data))
        for item in transportes:
            if isinstance(item, dict):
                chave_cte = str(item.get("chave", ""))
                tratamento = item.get("tratamento_credito", "NAO_CLASSIFICADO")
                if re.fullmatch(r"\d{44}", chave_cte) and tratamento in TRATAMENTOS_CREDITO_CTE and tratamento != "NAO_CLASSIFICADO":
                    classificacoes_credito_cte[chave_cte] = tratamento
            reg = item.get("d100", {}) if isinstance(item, dict) else {}
            if not isinstance(reg, dict) or reg.get("IND_OPER") != "0":
                continue
            chave = reg.get("CHV_CTE", "")
            data = reg.get("DT_A_P", "")
            if re.fullmatch(r"\d{44}", str(chave)) and data:
                datas[str(chave)] = _data_do_sped(str(data))
    for chave, data in datas.items():
        if datetime.strptime(data, "%d/%m/%Y").strftime("%m/%Y") != competencia:
            raise ValueError(f"Data informada para {chave} esta fora da competencia")

    return EstadoTesteXML(
        cnpj=cnpj, competencia=competencia, uf=uf,
        datas_entrada=datas, classificacoes_credito_cte=classificacoes_credito_cte,
        custeio_frete_cte_declarado=custeio_frete_cte_declarado,
        tipos_item_confirmados=tipos_item_confirmados,
        reaproveitamento_0200=reaproveitamento_0200,
        descricoes_unidades_confirmadas=descricoes_unidades_confirmadas,
        conferencia_catalogo_olist=conferencia_catalogo_olist,
        confirmacoes_bloco_e=dict(confirmacoes_bloco_e),
        confirmacoes_aplicabilidade=dict(confirmacoes_aplicabilidade),
        confirmacoes_difal_por_uf=dict(confirmacoes_difal_por_uf),
        correcoes_cde_documentadas=correcoes_cde_documentadas,
        confirmacoes=confirmacoes, cadastro=cadastro,
        formato_origem=str(tipo),
        cancelamentos_cte_documentados=cancelamentos_cte_documentados,
    )

