"""Correcao assistida D100/D190 a partir de TXT PVA e CT-e XML."""
from copy import deepcopy
from decimal import Decimal

import pytest

from src.sped.gerador_xml_importacao_d190_pva import preparar_correcoes_d190_pva
from src.sped.gerador_xml_referencia_pva import ReferenciaPVA


CNPJ = "68119724000273"


def _dados():
    docs = []
    pva = {}
    pais = {}
    chaves = []
    for indice, aliquota in enumerate(("12.00", "7.00")):
        chave = "3526110300733100740557001" + str(indice).zfill(18)
        valor = Decimal("26.05")
        imposto = (valor * Decimal(aliquota) / 100).quantize(Decimal("0.01"))
        docs.append({
            "chave": chave, "tratamento_credito": "CREDITO_A_CONFERIR",
            "d100": {
                "CHV_CTE": chave, "NUM_DOC": str(indice + 1),
                "COD_MOD": "57", "VL_DOC": "26.05",
                "VL_BC_ICMS": "REVISAR_CREDITO", "VL_ICMS": "REVISAR_CREDITO",
            },
            "d190": [{
                "CST_ICMS": "REVISAR_ORIGEM",
                "CFOP": "2353", "ALIQ_ICMS": aliquota,
                "VL_OPR": "26.05", "VL_BC_ICMS": "REVISAR_CREDITO",
                "VL_ICMS": "REVISAR_CREDITO",
                "BASE_ICMS_XML_INFORMADA": True,
                "BASE_ICMS_XML": "26.05",
                "ICMS_XML_INFORMADO": True,
                "ICMS_DESTACADO_XML": f"{imposto:.2f}",
                "REDUCAO_BC_XML": "",
            }],
        })
        pva[chave] = [{
            "CST_ICMS": "000", "CFOP": "2353",
            "ALIQ_ICMS": aliquota.replace(".", ","),
            "VL_OPR": "26,05", "VL_BC_ICMS": "26,05",
            "VL_ICMS": f"{imposto:.2f}".replace(".", ","),
            "VL_RED_BC": "0",
        }]
        pais[chave] = {
            "VL_BC_ICMS": "26,05",
            "VL_ICMS": f"{imposto:.2f}".replace(".", ","),
        }
        chaves.append(chave)
    previa = {
        "cnpj": CNPJ, "competencia": "11/2026", "uf": "SP",
        "transportes_d100": docs,
    }
    ref = ReferenciaPVA(
        cnpj=CNPJ, competencia="11/2026", uf="SP", total_linhas=99,
        contagem={"D100": 2, "D190": 2},
        chaves_d100=chaves, d190_por_chave=pva, d100_por_chave=pais,
    )
    declaracoes = {
        "cnpj_empresa": CNPJ, "competencia": "11/2026",
        "origem": "DECLARADO_PELO_USUARIO", "itens": [],
    }
    return ref, previa, declaracoes


def _propor(ref, previa, declaracoes):
    return preparar_correcoes_d190_pva(
        ref, previa, declaracoes_atuais=declaracoes,
        referencia_documental="CT-e XML e TXT PVA novembro 2026 conferidos",
        conferencia_fiscal_confirmada=True,
    )


def test_lote_valida_cte_pva_sem_auto_credito():
    ref, previa, declaracoes = _dados()
    originais = deepcopy((ref, previa, declaracoes))
    lote, resumo = _propor(ref, previa, declaracoes)
    assert resumo["ctes_conferidos"] == 2
    assert resumo["campos_novos"] == 12
    assert resumo["credito_e110_apropriado"] is False
    assert len(lote["itens"]) == 12
    assert (ref, previa, declaracoes) == originais


def test_rejeita_icms_pva_que_diverge_do_xml_sem_aplicar_parcial():
    ref, previa, declaracoes = _dados()
    primeira = ref.chaves_d100[0]
    ref.d190_por_chave[primeira][0]["VL_ICMS"] = "4,00"
    antes = deepcopy(declaracoes)
    with pytest.raises(ValueError, match="diverge"):
        _propor(ref, previa, declaracoes)
    assert declaracoes == antes


def test_rejeita_chave_ausente_e_cte_sem_credito():
    ref, previa, declaracoes = _dados()
    previa["transportes_d100"][0]["tratamento_credito"] = "SEM_CREDITO"
    with pytest.raises(ValueError, match="SEM_CREDITO"):
        _propor(ref, previa, declaracoes)
    ref, previa, declaracoes = _dados()
    ref.chaves_d100.pop()
    with pytest.raises(ValueError, match="Chaves"):
        _propor(ref, previa, declaracoes)


def test_rejeita_sem_aceite_e_nao_duplica():
    ref, previa, declaracoes = _dados()
    with pytest.raises(ValueError, match="Confirme"):
        preparar_correcoes_d190_pva(
            ref, previa, declaracoes_atuais=declaracoes,
            referencia_documental="CT-e validado", conferencia_fiscal_confirmada=False,
        )
    lote, _resumo = _propor(ref, previa, declaracoes)
    novo, info = _propor(ref, previa, lote)
    assert not info["campos_novos"]
    assert len(novo["itens"]) == len(lote["itens"])
