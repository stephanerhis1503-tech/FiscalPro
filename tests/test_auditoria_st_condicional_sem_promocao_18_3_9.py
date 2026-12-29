"""Regressao: candidato com CEST/MVA nao confirma ST na auditoria.

Dados totalmente sinteticos. Nao altera XML, SPED, banco nem regra fiscal.
"""
from src.services import icms_mg_lote_integracao_service as modulo


def _analisar(monkeypatch, *, decisao_confirmada: bool, st_confirmado: bool):
    dados = {
        "cest": "01.065.00",
        "mva_original": 71.78,
        "st_status": "CONDICIONAL - REVISAR APLICACAO",
        "st_confirmado": st_confirmado,
        "st_decisao_confirmada": decisao_confirmada,
        "aliquota_operacao": 12.0,
        "aliquota_interna_destino": 18.0,
        "aliquota_interna_confirmada": True,
        "aliquota_operacao_confirmada": True,
    }
    monkeypatch.setattr(
        modulo.ICMSUFService,
        "analisar",
        lambda *_a, **_kw: dict(dados),
    )
    monkeypatch.setattr(
        modulo.ICMSMGLoteIntegracaoService,
        "_referencia_st",
        staticmethod(lambda *_a, **_kw: {"referencia": "", "atualizado_em": ""}),
    )
    monkeypatch.setattr(
        modulo.ICMSMGLoteIntegracaoService,
        "_fem_mg",
        classmethod(lambda *_a, **_kw: {
            "aliquota": 0.0,
            "status": "NAO APLICAVEL NO CASO SINTETICO",
            "confirmado": True,
            "confiabilidade": 100.0,
            "fundamento": "",
            "fonte": "",
        }),
    )
    return modulo.ICMSMGLoteIntegracaoService.analisar(
        "85365090",
        contexto={
            "uf_origem": "SP",
            "uf_destino": "MG",
            "data_operacao": "2026-11-15",
            "operacao": "ENTRADA",
            "finalidade": "REVENDA",
        },
        descricao="ITEM SINTETICO DE CONFERENCIA",
    )


def test_cest_e_mva_com_decisao_condicional_nao_promovem_st(monkeypatch):
    resultado = _analisar(
        monkeypatch, decisao_confirmada=False, st_confirmado=False,
    )
    assert resultado["cest"] == "01.065.00"
    assert resultado["mva_original"] == 71.78
    assert resultado["st_confirmado"] is False
    assert resultado["st_decisao_confirmada"] is False
    assert resultado.get("mva_ajustada") is None
    assert resultado["confirmado"] is False
    assert "CONDICIONAL" in resultado["st_status"]


def test_decisao_fiscal_confirmada_preserva_promocao_de_enquadramento(monkeypatch):
    resultado = _analisar(
        monkeypatch, decisao_confirmada=True, st_confirmado=False,
    )
    assert resultado["st_confirmado"] is True
    assert resultado["st_decisao_confirmada"] is True
    assert resultado["st_responsabilidade_confirmada"] is False
    assert resultado["mva_ajustada"] is not None
    assert resultado["confirmado"] is False


def test_st_previamente_confirmada_nao_e_rebaixada(monkeypatch):
    resultado = _analisar(
        monkeypatch, decisao_confirmada=True, st_confirmado=True,
    )
    assert resultado["st_confirmado"] is True
    assert resultado["st_decisao_confirmada"] is True
    assert resultado["st_responsabilidade_confirmada"] is True
    assert resultado["mva_ajustada"] is not None
