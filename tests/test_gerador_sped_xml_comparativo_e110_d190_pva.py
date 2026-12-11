"""Comparativo E110 e D190 do PVA por chave de CT-e, sem alterar dados."""
from copy import deepcopy
from decimal import Decimal
from types import SimpleNamespace

import pytest

from src.sped.gerador_xml_bloco_e import CAMPOS_E110_SAIDA
from src.sped.gerador_xml_referencia_pva import (
    ReferenciaPVA, formatar_conferencia_e110_d190_pva,
)


CNPJ = "68119724000273"
CTE = "3" * 44


def _referencia():
    return ReferenciaPVA(
        cnpj=CNPJ, competencia="11/2026", uf="SP",
        total_linhas=178, contagem={"C100": 11, "D100": 9, "D190": 9},
        e110_campos={campo: "0,00" for campo in CAMPOS_E110_SAIDA},
        d190_por_chave={CTE: [{
            "CST_ICMS": "000", "CFOP": "2353",
            "ALIQ_ICMS": "12", "VL_OPR": "100,00",
            "VL_BC_ICMS": "100,00", "VL_ICMS": "12,00",
            "VL_RED_BC": "0,00",
        }]},
    )


def _previa():
    return SimpleNamespace(
        cnpj=CNPJ, competencia="11/2026", uf="SP",
        transportes_d100=[
            SimpleNamespace(
                chave=CTE, d100={"CHV_CTE": CTE},
                d190=[{
                    "CST_ICMS": "REVISAR_ORIGEM", "CFOP": "2353",
                    "ALIQ_ICMS": "12.00", "VL_OPR": "100.00",
                    "VL_BC_ICMS": "", "VL_ICMS": "",
                    "VL_RED_BC": "",
                }],
            ),
        ],
    )


def test_compara_d190_por_chave_sem_mutacoes():
    ref, previa = _referencia(), _previa()
    antes = deepcopy((ref, previa))
    texto = formatar_conferencia_e110_d190_pva(ref, previa)
    assert "E110: 14 campos lidos do PVA" in texto
    assert "VL_TOT_CREDITOS: 0,00" in texto
    assert f"CT-e {CTE} | D190 1: 4 campo(s) distintos" in texto
    assert "D190/grupos com diferencas a revisar: 1" in texto
    assert (ref, previa) == antes


def test_d190_equivalentes_numericamente():
    ref, previa = _referencia(), _previa()
    p = ref.d190_por_chave[CTE][0]
    previa.transportes_d100[0].d190 = [{
        campo: p[campo].replace(",", ".") for campo in p
    }]
    texto = formatar_conferencia_e110_d190_pva(ref, previa)
    assert "D190 sem diferencas nos campos comparados: 1" in texto
    assert "D190/grupos com diferencas a revisar: 0" in texto


def test_rejeita_outra_competencia():
    ref, previa = _referencia(), _previa()
    previa.competencia = "12/2026"
    with pytest.raises(ValueError, match="distintos"):
        formatar_conferencia_e110_d190_pva(ref, previa)


def test_compara_memoria_corrigida_e_preserva_xml_original():
    ref, previa = _referencia(), _previa()
    antes = deepcopy(previa)
    alvo = ref.d190_por_chave[CTE][0]
    memoria = {
        "cnpj": CNPJ, "competencia": "11/2026", "uf": "SP",
        "transportes_d100": [{
            "chave": CTE, "d100": {"CHV_CTE": CTE},
            "d190": [dict(alvo)],
        }],
    }
    texto = formatar_conferencia_e110_d190_pva(
        ref, previa,
        previa_corrigida=memoria,
        resultado_correcoes={
            "quantidade_aplicadas": 4,
            "quantidade_bloqueadas": 0,
        },
    )
    assert "MEMORIA CORRIGIDA" in texto
    assert "Correcoes C/D aplicadas em memoria: 4; bloqueadas: 0." in texto
    assert "D190 sem diferencas nos campos comparados: 1" in texto
    assert "D190/grupos com diferencas a revisar: 0" in texto
    assert previa == antes


def test_comparativo_exibe_correcoes_bloqueadas_sem_ocultar_pendencias():
    ref, previa = _referencia(), _previa()
    memoria = {
        "cnpj": CNPJ, "competencia": "11/2026", "uf": "SP",
        "transportes_d100": [{
            "chave": CTE, "d100": {"CHV_CTE": CTE},
            "d190": [dict(ref.d190_por_chave[CTE][0])],
        }],
    }
    texto = formatar_conferencia_e110_d190_pva(
        ref, previa, previa_corrigida=memoria,
        resultado_correcoes={
            "quantidade_aplicadas": 0, "quantidade_bloqueadas": 1,
        },
    )
    assert "ATENCAO: correcoes bloqueadas" in texto
    assert "D190 sem diferencas nos campos comparados: 1" in texto


def test_comparativo_rejeita_memoria_de_outra_empresa():
    ref, previa = _referencia(), _previa()
    memoria = {
        "cnpj": "11111111111111", "competencia": "11/2026",
        "uf": "SP", "transportes_d100": [],
    }
    with pytest.raises(ValueError, match="outra empresa"):
        formatar_conferencia_e110_d190_pva(
            ref, previa, previa_corrigida=memoria,
        )
