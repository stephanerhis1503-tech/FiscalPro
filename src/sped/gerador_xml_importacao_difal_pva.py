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



def preparar_rascunho_e310_pva(
    referencia: ReferenciaPVA,
    declaracoes_atuais: Mapping[str, object],
) -> tuple[dict[str, object], dict[str, object]]:
    """Copia E310 do PVA para RASCUNHO; nao aprova E310 nem cria E116/E316.

    Preserva as guias previamente revisadas e rejeita sobrescrever qualquer
    apuracao ja preenchida. O PVA calcula valores que exigem revisao fiscal.
    """
    identidade = (
        declaracoes_atuais.get("cnpj_empresa"),
        declaracoes_atuais.get("competencia"),
        declaracoes_atuais.get("uf_origem"),
        declaracoes_atuais.get("origem"),
    )
    if identidade != (
        referencia.cnpj, referencia.competencia, referencia.uf,
        "DECLARADO_PELO_USUARIO",
    ):
        raise ValueError("TXT PVA e previa de CNPJ, competencia ou UF diferentes")
    if not referencia.ufs:
        raise ValueError("TXT do PVA sem registros E300/E310")
    declaracoes = deepcopy(dict(declaracoes_atuais))
    destinos = declaracoes.get("ufs")
    if not isinstance(destinos, dict) or set(destinos) != set(referencia.ufs):
        raise ValueError("UFs do PVA e da previa XML divergentes; nao mesclar periodos")

    def numero(valor: object, nome: str) -> Decimal:
        try:
            valor_texto = str(valor).strip().replace(",", ".")
            resultado = Decimal(valor_texto)
        except (ValueError, ArithmeticError) as exc:
            raise ValueError(f"{nome}: valor E310 invalido") from exc
        if (not resultado.is_finite() or resultado < 0
                or resultado != resultado.quantize(Decimal("0.01"))):
            raise ValueError(f"{nome}: valor negativo ou com mais de 2 decimais")
        return resultado

    movimentos = (
        "VL_TOT_DEBITOS_DIFAL", "VL_OUT_DEB_DIFAL",
        "VL_TOT_CREDITOS_DIFAL", "VL_OUT_CRED_DIFAL",
        "VL_TOT_DEB_FCP", "VL_OUT_DEB_FCP",
        "VL_TOT_CRED_FCP", "VL_OUT_CRED_FCP",
    )
    indicadores_propostos: list[str] = []
    ufs_sem_e316: list[str] = []
    divergencias_e316: list[str] = []
    for uf, origem in sorted(referencia.ufs.items()):
        if uf == referencia.uf:
            raise ValueError("E310 de UF de origem exige revisao especifica")
        item = destinos[uf]
        if not isinstance(item, dict):
            raise ValueError(f"{uf}: declaracao atual invalida")
        anterior = item.get("e310") or {}
        if (item.get("revisado") is True
                or not isinstance(anterior, Mapping)
                or any(str(valor or "").strip() for valor in anterior.values())):
            raise ValueError(f"{uf}: E310 ja preenchido; nao sobrescrever")
        if len(origem.get("e310", [])) != 1:
            raise ValueError(f"{uf}: esperado exatamente um registro E310 no PVA")
        campos = origem["e310"][0].get("campos")
        if not isinstance(campos, Mapping) or set(campos) != {
            "IND_MOV_FCP_DIFAL", *CAMPOS_E310,
        }:
            raise ValueError(f"{uf}: E310 do PVA incompleto")
        indicador = str(campos["IND_MOV_FCP_DIFAL"]).strip()
        if indicador not in ("0", "1"):
            raise ValueError(f"{uf}: IND_MOV_FCP_DIFAL invalido")
        numericos = {
            campo: numero(campos[campo], f"{uf}.{campo}")
            for campo in CAMPOS_E310
        }
        if indicador == "0" and any(numericos[campo] > 0 for campo in movimentos):
            # Ajuste de indicador proposto por movimento documental; NAO e
            # autorizacao de recolhimento, credito, saldo nem E316.
            indicador = "1"
            indicadores_propostos.append(uf)
        e310 = {
            "IND_MOV_FCP_DIFAL": indicador,
            **{campo: str(campos[campo]).strip() for campo in CAMPOS_E310},
        }
        guias = item.get("e316") or []
        if not isinstance(guias, list):
            raise ValueError(f"{uf}: E316 preexistente invalido")
        total_e316 = sum(
            (numero(g["VL_OR"], f"{uf}.E316") for g in guias),
            Decimal("0.00"),
        )
        recolher = sum(
            (numericos[campo] for campo in (
                "VL_RECOL_DIFAL", "DEB_ESP_DIFAL",
                "VL_RECOL_FCP", "DEB_ESP_FCP",
            )), Decimal("0.00"),
        )
        if not guias:
            ufs_sem_e316.append(uf)
        elif total_e316 != recolher:
            divergencias_e316.append(uf)
        item["e310"] = e310
        item["revisado"] = False
        item["documentos_conciliados"] = False
        item["origem_e310_rascunho"] = "TXT_PVA_NAO_HOMOLOGADO"
        # NAO modificar a lista E316, os codigos nem as referencias.

    return declaracoes, {
        "ufs_rascunho": sorted(referencia.ufs),
        "indicadores_propostos_1": indicadores_propostos,
        "ufs_sem_e316": ufs_sem_e316,
        "ufs_e316_divergentes": divergencias_e316,
        "apto_transmitir": False,
        "aprovacoes_efetuadas": 0,
    }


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
