"""D190: valores ausentes dos dois lados nao sao divergencias PVA x XML.

Fixtures inteiramente sinteticas; nao validam direito a credito nem fiscalidade.
"""
from types import SimpleNamespace

from src.sped.gerador_xml_referencia_pva import (
    ReferenciaPVA, formatar_conferencia_e110_d190_pva,
)

CHAVE = "1" * 44


def _comparar(valor_xml: str, valor_pva: str) -> str:
    ref = ReferenciaPVA(
        cnpj="0" * 14, competencia="12/2026", uf="SP", total_linhas=2,
        contagem={"D190": 1},
        d190_por_chave={CHAVE: [{
            "CST_ICMS": "000", "CFOP": "1353", "ALIQ_ICMS": valor_pva,
            "VL_OPR": "26,05", "VL_BC_ICMS": "26,05",
            "VL_ICMS": "3,13", "VL_RED_BC": "0,00",
        }]},
    )
    previa = SimpleNamespace(
        cnpj=ref.cnpj, competencia=ref.competencia, uf=ref.uf,
        transportes_d100=[{
            "chave": CHAVE,
            "d100": {"CHV_CTE": CHAVE},
            "d190": [{
                "CST_ICMS": "000", "CFOP": "1353",
                "ALIQ_ICMS": valor_xml, "VL_OPR": "26.05",
                "VL_BC_ICMS": "26.05", "VL_ICMS": "3.13",
                "VL_RED_BC": "0.00",
            }],
        }],
    )
    return formatar_conferencia_e110_d190_pva(ref, previa)


def test_vazios_em_ambos_sao_alerta_de_completude_nao_divergencia():
    texto = _comparar("", "")
    assert "D190/grupos com diferencas a revisar: 0" in texto
    assert "D190/grupos sem divergencia mas incompletos em ambos: 1" in texto
    assert "ALIQ_ICMS" in texto


def test_divergencia_numerica_real_permanece_sinalizada():
    texto = _comparar("12.00", "19,50")
    assert "D190/grupos com diferencas a revisar: 1" in texto
    assert "D190/grupos sem divergencia mas incompletos em ambos: 0" in texto


def test_valores_numericos_equivalentes_nao_divergem():
    texto = _comparar("12.00", "12,00")
    assert "D190/grupos com diferencas a revisar: 0" in texto
    assert "D190 sem diferencas nos campos comparados: 1" in texto
