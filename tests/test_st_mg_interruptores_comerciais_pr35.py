"""Regressoes sinteticas para descricoes de interruptores de motocicletas.

Nao cadastra regras fiscais nem altera SPED/XML ou bancos locais.
"""
import pytest

from src.services.icms_st_mg_service import (
    ICMSSTMGService as ST,
    FINALIDADE_AUTO_CONFIRMADA,
    FINALIDADE_AUTO_NAO_INFORMADA,
)


CANDIDATOS = [
    {
        "ncm_digitos": "853650",
        "cest": "01.065.00",
        "segmento": "AUTOPEÇAS",
        "descricao": "Interruptores e seccionadores e comutadores",
        "item": "65.0",
    },
    {
        "ncm_digitos": "853650",
        "cest": "09.004.00",
        "segmento": "LAMPADAS, REATORES E STARTERS",
        "descricao": "Starter para lampadas",
        "item": "4.0",
    },
]


@pytest.mark.parametrize("descricao", [
    "INTERRUP FREIO TRAS TORNADO250 0108",
    "CHAVE DE LUZ TITAN150 08FAN 09",
])
def test_componente_com_modelo_moto_prioriza_cest_especifico(descricao):
    assert ST._descricao_indica_interruptor(descricao)
    assert ST.inferir_finalidade_automotiva(descricao) == FINALIDADE_AUTO_CONFIRMADA
    escolhido, ambiguo = ST._selecionar_candidato(CANDIDATOS, descricao)
    assert escolhido["cest"] == "01.065.00"
    assert ambiguo is False


@pytest.mark.parametrize("descricao", [
    "CHAVE DE LUZ RESIDENCIAL",
    "INTERRUP FREIO TRAS",
])
def test_sem_identificacao_da_moto_nao_confirma_finalidade_auto(descricao):
    assert ST.inferir_finalidade_automotiva(descricao) == FINALIDADE_AUTO_NAO_INFORMADA


@pytest.mark.parametrize("descricao", [
    "CAPA INTERRUP FREIO TRAS TORNADO250",
    "MIOLO CHAVE DE LUZ TITAN150",
    "SUPORTE CHAVE DE LUZ TITAN150",
])
def test_partes_avulsas_nao_reconhecidas_como_interruptor_completo(descricao):
    assert not ST._descricao_indica_interruptor(descricao)
