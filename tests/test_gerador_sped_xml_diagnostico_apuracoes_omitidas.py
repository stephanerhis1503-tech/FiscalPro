"""Diagnostico em read-only de E316 na memoria versus TXT de teste."""
from copy import deepcopy

from src.sped.gerador_xml_exportacao_integral import (
    diagnosticar_apuracoes_omitidas_txt,
)


def test_e316_em_memoria_nao_exportados_alertados_sem_mutar_previa():
    previa = {
        "cnpj": "68119724000273",
        "competencia": "12/2026",
        "confirmacoes_difal_por_uf": {
            "ufs": {
                "MG": {"revisado": False, "e316": [
                    {"documentacao_validada": True, "VL_OR": "88.92"},
                    {"documentacao_validada": True, "VL_OR": "15.60"},
                ]},
                "ES": {"revisado": False, "e316": []},
            }
        },
    }
    anterior = deepcopy(previa)
    linhas = [
        "|0000|020|0|",
        "|C101|0,00|15,60|0,00|",
        "|E110|3700,07||0,00|0,00|||0,00|0,00|0,00||||||",
        "|E990|4|",
    ]
    resultado = diagnosticar_apuracoes_omitidas_txt(previa, linhas)
    assert resultado["documentados_e316_memoria"] == 2
    assert resultado["e316_nao_exportados"] == 2
    assert resultado["ufs_e310_pendentes"] == 2
    assert resultado["e110_campos_vazios"] > 0
    assert resultado["e116_exportados"] == 0
    assert any("NAO reimporte as guias" in x for x in resultado["observacoes"])
    assert any("nenhum E300/E310" in x for x in resultado["observacoes"])
    assert previa == anterior


def test_e316_exportados_nao_sao_contados_omitidos():
    previa = {
        "confirmacoes_difal_por_uf": {
            "ufs": {"AL": {"revisado": True, "e316": [
                {"documentacao_validada": True, "VL_OR": "0.70"}
            ]}},
        }
    }
    linhas = ["|E300|AL|01122026|31122026|", "|E310|1|", "|E316|003|0,70|",
              "|E990|4|"]
    resultado = diagnosticar_apuracoes_omitidas_txt(previa, linhas)
    assert resultado["documentados_e316_memoria"] == 1
    assert resultado["e316_exportados"] == 1
    assert resultado["e316_nao_exportados"] == 0
    assert resultado["ufs_e310_pendentes"] == 0
