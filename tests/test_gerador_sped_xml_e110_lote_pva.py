"""Revisao E110 por lote PVA, com comprovacoes independentes e sem mutacao."""
from copy import deepcopy
from decimal import Decimal

import pytest

from src.sped.gerador_xml_apuracao import ConfirmacoesICMSXML
from src.sped.gerador_xml_bloco_e import CAMPOS_E110_SAIDA
from src.sped.gerador_xml_e110_lote_pva import preparar_e110_lote_pva
from src.sped.gerador_xml_referencia_pva import ReferenciaPVA

CNPJ = "68119724000273"


def _dados():
    e110 = {nome: "0" for nome in CAMPOS_E110_SAIDA}
    e110.update({
        "VL_TOT_DEBITOS": "188,50",
        "VL_TOT_CREDITOS": "26,86",
        "VL_SLD_APURADO": "161,64",
        "VL_ICMS_RECOLHER": "161,64",
    })
    chaves = ["1"*44, "2"*44]
    impostos = ["3,13", "23,73"]
    d190 = {}
    ctes = []
    for chave, icms in zip(chaves, impostos):
        grupo = {
            "CST_ICMS": "000", "CFOP": "2353",
            "ALIQ_ICMS": "12", "VL_OPR": "26,05",
            "VL_BC_ICMS": "26,05", "VL_ICMS": icms,
            "VL_RED_BC": "0",
        }
        d190[chave] = [dict(grupo)]
        ctes.append({
            "chave": chave,
            "d100": {"CHV_CTE": chave},
            "d190": [dict(grupo)],
            "tratamento_credito": "CREDITO_A_CONFERIR",
        })
    ref = ReferenciaPVA(
        cnpj=CNPJ, competencia="11/2026", uf="SP", total_linhas=178,
        contagem={"C100": 11, "D100": 2, "D190": 2},
        e110={
            "debitos": Decimal("188.50"), "creditos": Decimal("26.86"),
            "recolher": Decimal("161.64"),
        },
        e110_campos=e110,
        e116=[{"campos": {"VL_OR": "161,64"}}],
        chaves_d100=chaves,
        d190_por_chave=d190,
    )
    previa = {
        "cnpj": CNPJ, "competencia": "11/2026", "uf": "SP",
        "transportes_d100": ctes,
        "memoria_pre_apuracao_e110": {
            "cnpj": CNPJ, "competencia": "11/2026",
            "total_icms_c190_saidas_xml": "188.50",
        },
    }
    return ref, previa, ConfirmacoesICMSXML(CNPJ, "11/2026")


def _chamar(ref, previa, c, **kw):
    return preparar_e110_lote_pva(
        ref, c, previa_corrigida=previa,
        referencia_apuracao="Apuracao contabil C190 e NF-e 11/2026",
        referencia_creditos="Credito de frete CT-e revisado para a atividade",
        referencia_saldo_transferencia="Saldo novembro e EFD anterior conciliados",
        revisao_fiscal_creditos_confirmada=True,
        conciliacao_documentos_confirmada=True,
        revisao_transferencia_confirmada=True, **kw,
    )


def test_e110_documenta_11_campos_e_deriva_16164_sem_mutar_fontes():
    ref, previa, c = _dados()
    antes = deepcopy((ref, previa, c))
    novo, resultado = _chamar(ref, previa, c)
    assert len(novo.campos_e110_documentados) == 11
    assert novo.campos_e110_declarados()["VL_TOT_CREDITOS"] == "26.86"
    assert novo.campos_e110_declarados()["VL_SLD_CREDOR_ANT"] == "0.00"
    assert novo.referencia_transferencia_revisada
    assert novo.referencia_documentos_conciliados
    assert resultado["e110_recolher"] == "161.64"
    assert not resultado["credito_apropriado_automaticamente"]
    assert (ref, previa, c) == antes


def test_bloqueia_sem_aceite_independente():
    ref, previa, c = _dados()
    with pytest.raises(ValueError, match="tres aceites"):
        preparar_e110_lote_pva(
            ref, c, previa_corrigida=previa,
            referencia_apuracao="Apuracao contabil do mes",
            referencia_creditos="Credito CT-e conferido",
            referencia_saldo_transferencia="EFD anterior foi analisada",
            revisao_fiscal_creditos_confirmada=False,
            conciliacao_documentos_confirmada=True,
            revisao_transferencia_confirmada=True,
        )


def test_bloqueia_credito_divergente_sem_mutacoes():
    ref, previa, c = _dados()
    ref.e110_campos["VL_TOT_CREDITOS"] = "27,00"
    antes = deepcopy(c)
    with pytest.raises(ValueError, match="difere do credito E110"):
        _chamar(ref, previa, c)
    assert c == antes


def test_bloqueia_quando_cte_sem_credito():
    ref, previa, c = _dados()
    previa["transportes_d100"][0]["tratamento_credito"] = "SEM_CREDITO"
    with pytest.raises(ValueError, match="SEM_CREDITO"):
        _chamar(ref, previa, c)


def test_bloqueia_saldo_ou_debito_divergente():
    ref, previa, c = _dados()
    previa["memoria_pre_apuracao_e110"]["total_icms_c190_saidas_xml"] = "187.00"
    with pytest.raises(ValueError, match="difere de C190"):
        _chamar(ref, previa, c)
