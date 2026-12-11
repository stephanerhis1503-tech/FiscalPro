"""Revisao assistida da aplicabilidade G/H/K/1 com dados do TXT PVA."""
from copy import deepcopy

import pytest

from src.sped.gerador_xml_blocos_estrutura import CAMPOS_1010
from src.sped.gerador_xml_blocos_pva_lote import propor_blocos_auxiliares_pva
from src.sped.gerador_xml_referencia_pva import ReferenciaPVA

CNPJ = "68119724000273"


def _entrada():
    bloco = {
        "indicador": "1", "aberturas": 1, "encerramentos": 1,
        "registros_adicionais": [], "indicadores_1010": [],
    }
    referencia = ReferenciaPVA(
        cnpj=CNPJ, competencia="11/2026", uf="SP",
        total_linhas=178, contagem={},
        blocos_auxiliares={
            "G": dict(bloco), "H": dict(bloco), "K": dict(bloco),
            "1": {
                **bloco, "indicador": "0",
                "indicadores_1010": ["N"] * len(CAMPOS_1010),
            },
        },
    )
    declaracoes = {
        "cnpj_empresa": CNPJ, "competencia": "11/2026",
        "uf": "SP", "origem": "DECLARADO_PELO_USUARIO", "blocos": {},
    }
    return referencia, declaracoes


def _propor(ref, d):
    return propor_blocos_auxiliares_pva(
        ref, declaracoes_atuais=d,
        referencia_documental="Revisao de inventario CIAP RCPE e 1010 confirmada",
        revisao_fiscal_confirmada=True,
    )


def test_lote_quatro_blocos_sem_fabricar_respostas():
    ref, d = _entrada()
    antes = deepcopy((ref, d))
    out, resumo = _propor(ref, d)
    assert resumo["blocos_propostos"] == ["G", "H", "K", "1"]
    assert out["blocos"]["1"]["indicadores_1010"] == dict(
        zip(CAMPOS_1010, ["N"] * len(CAMPOS_1010))
    )
    assert (ref, d) == antes


def test_bloco_adicional_continua_pendente_nao_zerado():
    ref, d = _entrada()
    ref.blocos_auxiliares["H"]["registros_adicionais"] = ["H005"]
    out, info = _propor(ref, d)
    assert "H" not in info["blocos_propostos"]
    assert "H" not in out["blocos"]
    assert any(x.startswith("H:") for x in info["blocos_nao_inferidos"])


def test_1010_s_impossibilita_sem_registros():
    ref, d = _entrada()
    ref.blocos_auxiliares["1"]["indicadores_1010"][0] = "S"
    out, info = _propor(ref, d)
    assert "1" not in out["blocos"]
    assert any(x.startswith("1:") for x in info["blocos_nao_inferidos"])


def test_sem_confirmacao_ou_identidade_divergente():
    ref, d = _entrada()
    with pytest.raises(ValueError, match="Confirme"):
        propor_blocos_auxiliares_pva(
            ref, declaracoes_atuais=d,
            referencia_documental="Documentos revisados", revisao_fiscal_confirmada=False,
        )
    d["competencia"] = "12/2026"
    with pytest.raises(ValueError, match="nao correspondem"):
        _propor(ref, d)


def test_ja_revisado_nao_duplicar_e_conflito_bloqueia():
    ref, d = _entrada()
    primeiro, resumo = _propor(ref, d)
    segundo, novo_resumo = _propor(ref, primeiro)
    assert segundo == primeiro
    assert novo_resumo["blocos_propostos"] == []
    segundo["blocos"]["G"]["situacao"] = "CIAP_A_ESCRITURAR"
    with pytest.raises(ValueError, match="conflitante"):
        _propor(ref, segundo)
