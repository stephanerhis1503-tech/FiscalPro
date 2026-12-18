"""Testes de importacao assistida de cadastro e E116 do PVA, sem auto-credito."""
from copy import deepcopy
from decimal import Decimal

import pytest

from src.sped.gerador_xml_importacao_cadastro_e116_pva import (
    propor_cadastro_efd_pva, propor_e116_pva,
)
from src.sped.gerador_xml_referencia_pva import ReferenciaPVA

CNPJ = "68119724000273"


def _pva():
    return ReferenciaPVA(
        cnpj=CNPJ, competencia="11/2026", uf="SP",
        total_linhas=178, contagem={"C100": 11, "D100": 9},
        e110={"debitos": Decimal("188.50"), "creditos": Decimal("26.86"),
              "recolher": Decimal("161.64")},
        e116=[{
            "cod_or": "000", "valor": Decimal("161.64"),
            "vencimento": "21122026", "cod_rec": "046-2",
            "mes_ref": "112026",
            "campos": {
                "COD_OR": "000", "VL_OR": "161,64",
                "DT_VCTO": "21122026", "COD_REC": "046-2",
                "NUM_PROC": "", "IND_PROC": "", "PROC": "",
                "TXT_COMPL": "", "MES_REF": "112026",
            },
        }],
        cadastro_0000={
            "NOME": "EMPRESA TESTE LTDA", "IE": "110042490114",
            "COD_MUN": "3550308", "IND_PERFIL": "B", "IND_ATIV": "1",
        },
        cadastro_0100={
            "NOME": "CONTADOR TESTE", "CPF": "52998224725",
            "CRC": "SP123456", "CNPJ": "", "CEP": "", "END": "",
            "NUM": "", "COMPL": "", "BAIRRO": "", "FONE": "",
            "FAX": "", "EMAIL": "", "COD_MUN": "",
        },
    )


def _bloco():
    return {
        "cnpj_empresa": CNPJ, "competencia": "11/2026",
        "origem": "DECLARADO_PELO_USUARIO",
        "ajustes_e111": [], "obrigacoes_e116": [],
        "revisao_ajustes_e111_confirmada": False,
        "revisao_obrigacoes_e116_confirmada": False,
    }


def test_cadastro_importado_sem_mudar_referencia():
    ref = _pva()
    original = deepcopy(ref)
    cadastro = propor_cadastro_efd_pva(
        ref, cnpj=CNPJ, competencia="11/2026", uf="SP",
        revisao_documental_confirmada=True,
    )
    assert cadastro.cadastro_efd["perfil_efd"] == "B"
    assert cadastro.cadastro_efd["ind_ativ"] == "1"
    assert cadastro.cadastro_efd["nome_contador"] == "CONTADOR TESTE"
    assert cadastro.fonte == "TXT_PVA_REVISADO_PELO_USUARIO"
    assert ref == original


def test_e116_importado_sem_duplicar_e_sem_preencher_e110():
    ref, bloco = _pva(), _bloco()
    originais = deepcopy((ref, bloco))
    proposta = propor_e116_pva(
        ref, cnpj=CNPJ, competencia="11/2026", uf="SP",
        declaracoes_atuais=bloco, revisao_documental_confirmada=True,
    )
    assert len(proposta["obrigacoes_e116"]) == 1
    assert proposta["obrigacoes_e116"][0]["COD_REC"] == "046-2"
    assert proposta["obrigacoes_e116"][0]["VL_OR"] == "161,64"
    assert proposta["revisao_obrigacoes_e116_confirmada"]
    assert "campos_e110_documentados" not in proposta
    assert (ref, bloco) == originais
    with pytest.raises(ValueError, match="duplicar|sobrescrever"):
        propor_e116_pva(
            ref, cnpj=CNPJ, competencia="11/2026", uf="SP",
            declaracoes_atuais=proposta, revisao_documental_confirmada=True,
        )


def test_bloqueios_cadastro_pva():
    ref = _pva()
    kw = dict(cnpj=CNPJ, competencia="11/2026", uf="SP")
    with pytest.raises(ValueError, match="Confirme"):
        propor_cadastro_efd_pva(ref, **kw)
    with pytest.raises(ValueError, match="outro CNPJ"):
        propor_cadastro_efd_pva(
            ref, cnpj="11111111111111", competencia="11/2026", uf="SP",
            revisao_documental_confirmada=True,
        )
    cad = propor_cadastro_efd_pva(
        ref, **kw, revisao_documental_confirmada=True,
    )
    with pytest.raises(ValueError, match="nao sobrescrever"):
        propor_cadastro_efd_pva(
            ref, **kw, cadastro_existente=cad,
            revisao_documental_confirmada=True,
        )


def test_bloqueios_e116():
    ref, bloco = _pva(), _bloco()
    kw = dict(
        cnpj=CNPJ, competencia="11/2026", uf="SP",
        declaracoes_atuais=bloco,
    )
    with pytest.raises(ValueError, match="Confirme"):
        propor_e116_pva(ref, **kw)
    ref.e116[0]["campos"]["VL_OR"] = "162,64"
    with pytest.raises(ValueError, match="diverge"):
        propor_e116_pva(ref, **kw, revisao_documental_confirmada=True)
    ref = _pva()
    ref.alertas.append("TXT com problema")
    with pytest.raises(ValueError, match="alertas"):
        propor_e116_pva(
            ref, **kw, revisao_documental_confirmada=True,
        )
