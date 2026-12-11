"""Proposta revisavel de E300/E310/E316 a partir do TXT do PVA.

O TXT e referencia documental. Esta rotina nao importa outros blocos, nao
reconhece pagamentos, nao apropria credito e nao libera transmissao.
"""
from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from decimal import Decimal

from src.sped.gerador_xml_e300_e310_e316 import (
    CAMPOS_E310, CAMPOS_E316, preparar_e300_e310_e316,
)
from src.sped.gerador_xml_referencia_pva import ReferenciaPVA


def preparar_proposta_difal_pva(
    referencia: ReferenciaPVA, declaracoes_atuais: Mapping[str, object],
    *, triagens: list[Mapping[str, object]] | None = None,
    comprovantes_conferidos: bool = False,
) -> dict[str, object]:
    """Prepara NOVA declaracao, sem alterar origem. So processa com confirmacao.

    Exige conciliacao de documentos e GNRE/guia por UF pelo responsavel;
    cada campo monetario (inclusive zeros) precisa constar do TXT.
    """
    if not comprovantes_conferidos:
        raise ValueError("Faltou a confirmacao de XMLs, GNREs, codigos e vencimentos")
    if referencia.alertas:
        raise ValueError("TXT PVA possui alertas; corrija e importe a versao revisada")
    if not referencia.ufs:
        raise ValueError("TXT PVA nao contem E300/E310/E316 a conferir")
    if (
        str(declaracoes_atuais.get("cnpj_empresa")) != referencia.cnpj
        or str(declaracoes_atuais.get("competencia")) != referencia.competencia
        or str(declaracoes_atuais.get("uf_origem")) != referencia.uf
        or declaracoes_atuais.get("origem") != "DECLARADO_PELO_USUARIO"
    ):
        raise ValueError("CNPJ, competencia, UF ou origem nao correspondem ao TXT")
    declaracoes = deepcopy(dict(declaracoes_atuais))
    ufs_atuais = declaracoes.get("ufs")
    if not isinstance(ufs_atuais, dict):
        raise ValueError("Declaracoes por UF invalidas")
    if set(referencia.ufs) != set(ufs_atuais):
        raise ValueError("UFs do TXT divergentes das UFs da previa XML; conferir lote")
    if triagens:
        ufs_xml = {
            str(t["uf_destino"]) for t in triagens
            if isinstance(t, Mapping) and t.get("uf_destino")
        }
        if set(referencia.ufs) != ufs_xml:
            raise ValueError("UFs do TXT nao conferem com os destinos identificados nos XMLs")

    for uf, origem in referencia.ufs.items():
        atual = ufs_atuais[uf]
        if atual.get("e316") or any(str(v).strip() for v in atual.get("e310", {}).values()):
            raise ValueError(
                f"{uf}: apuracao ja preenchida nesta sessao; "
                "nao sobrescrever nem duplicar lancamentos"
            )
        if len(origem["e310"]) != 1 or not origem["e316"]:
            raise ValueError(f"{uf}: TXT sem apuracao unica ou sem guias E316")
        e310 = origem["e310"][0]
        campos_e310 = e310.get("campos")
        if not isinstance(campos_e310, Mapping) or set(campos_e310) != {
            "IND_MOV_FCP_DIFAL", *CAMPOS_E310
        }:
            raise ValueError(f"{uf}: TXT nao contem E310 completo")
        if campos_e310["IND_MOV_FCP_DIFAL"] != "1":
            raise ValueError(f"{uf}: IND_MOV deve estar revisado como com operacoes")
        if any(not str(v).strip() for v in campos_e310.values()):
            raise ValueError(f"{uf}: campo E310 sem valor expresso")
        guias = []
        for i, guia in enumerate(origem["e316"], start=1):
            campos = guia.get("campos")
            if not isinstance(campos, Mapping) or set(campos) != set(CAMPOS_E316):
                raise ValueError(f"{uf}: E316 {i} incompleto")
            if any(not str(campos[k]).strip() for k in (
                "COD_OR", "VL_OR", "DT_VCTO", "COD_REC", "MES_REF"
            )):
                raise ValueError(f"{uf}: E316 {i} sem codigo, vencimento ou valor")
            guias.append({
                **dict(campos),
                "documentacao_validada": True,
                "referencia_documental": (
                    f"GNRE {uf} #{i} - TXT PVA conferido {referencia.competencia}"
                ),
            })
        a_recolher = Decimal(str(e310["a_recolher"]))
        total_guias = sum((Decimal(str(g["VL_OR"]).replace(",", ".")) for g in guias), Decimal("0"))
        if a_recolher != total_guias:
            raise ValueError(f"{uf}: E310 nao concilia com as guias E316")
        declaracoes["ufs"][uf] = {
            **atual,
            "revisado": True,
            "referencia_documental": (
                f"TXT PVA e GNREs conferidos - {referencia.competencia} - {uf}"
            ),
            "documentos_conciliados": True,
            "codigos_receita_conferidos": True,
            "e310": dict(campos_e310),
            "e316": guias,
        }
    auditoria = preparar_e300_e310_e316(
        cnpj=referencia.cnpj, competencia=referencia.competencia,
        uf_origem=referencia.uf, declaracoes=declaracoes,
        triagens=triagens or [],
    )
    if auditoria["ufs_sem_candidato"] or auditoria["total_pendencias"]:
        detalhes = ", ".join(p["codigo"] for p in auditoria["pendencias"][:5])
        raise ValueError(
            f"Proposta DIFAL bloqueada: {detalhes or 'inconsistencia entre registros'}"
        )
    return declaracoes
