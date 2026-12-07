"""Comparativo documental PVA versus previa XML, sem alterar lancamentos."""
from dataclasses import dataclass, field
from decimal import Decimal
from types import SimpleNamespace

import pytest

from src.sped.gerador_xml_referencia_pva import (
    ReferenciaPVA, formatar_conferencia_previa_x_pva,
)


def _referencia():
    return ReferenciaPVA(
        cnpj="00000000000000", competencia="11/2026", uf="SP",
        total_linhas=178, contagem={"C100": 11, "D100": 9, "D190": 9},
        e110={
            "debitos": Decimal("188.50"),
            "creditos": Decimal("26.86"),
            "recolher": Decimal("161.64"),
        },
        e116=[{"valor": "161,64"}],
        ufs={"MG": {"e310": [{}], "e316": [{}, {}]}},
    )


def _previa():
    return SimpleNamespace(
        cnpj="00000000000000", competencia="11/2026", uf="SP",
        documentos=[{} for _ in range(11)],
        transportes_d100=[{} for _ in range(9)],
        confirmacoes_apuracao={},
        confirmacoes_bloco_e={},
        confirmacoes_difal_por_uf={"ufs": {
            "MG": {"revisado": True, "e310": {}, "e316": []}
        }},
        cadastro_preliminar={},
    )


def test_distingue_pva_validado_de_previa_nao_confirmada():
    previa = _previa()
    anterior = dict(vars(previa))
    resultado = formatar_conferencia_previa_x_pva(_referencia(), previa)
    assert "Quantidades de documentos coincidem" in resultado
    assert "E110 do TXT nao foi restaurado" in resultado
    assert "E116: 1 obrigacao(oes) no PVA; 0" in resultado
    assert "UFs revisadas na sessao: MG" in resultado
    assert "Pendencias da previa nao sao erros novos do PVA" in resultado
    assert vars(previa) == anterior


def test_rejeita_empresa_periodo_diferente():
    p = _previa()
    p.competencia = "12/2026"
    with pytest.raises(ValueError, match="diferentes"):
        formatar_conferencia_previa_x_pva(_referencia(), p)


def test_sinaliza_documentos_faltantes():
    p = _previa()
    p.documentos.pop()
    assert "Quantidade de documentos DIVERGENTE" in (
        formatar_conferencia_previa_x_pva(_referencia(), p)
    )
