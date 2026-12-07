"""Cruzamento de chaves entre XML e TXT PVA sem alterar a previa."""
from decimal import Decimal
from types import SimpleNamespace

from src.sped.gerador_xml_referencia_pva import (
    ReferenciaPVA, formatar_conferencia_previa_x_pva,
)


def test_chaves_iguais_nao_dependem_apenas_da_quantidade():
    chaves_nfe = ["1" * 44, "2" * 44]
    chave_cte = "3" * 44
    ref = ReferenciaPVA(
        cnpj="00000000000000", competencia="11/2026", uf="SP",
        total_linhas=12, contagem={"C100": 2, "D100": 1, "D190": 1},
        chaves_c100=chaves_nfe, chaves_d100=[chave_cte],
    )
    previa = SimpleNamespace(
        cnpj=ref.cnpj, competencia=ref.competencia, uf=ref.uf,
        documentos=[
            SimpleNamespace(c100={"CHV_NFE": chaves_nfe[0]}),
            SimpleNamespace(c100={"CHV_NFE": "4" * 44}),
        ],
        transportes_d100=[SimpleNamespace(d100={"CHV_CTE": chave_cte})],
    )
    texto = formatar_conferencia_previa_x_pva(ref, previa)
    assert "Quantidades de documentos coincidem" in texto
    assert "CHAVES C100: 1 coincidentes; 1 so no PVA; 1 so nos XMLs." in texto
    assert "CHAVES D100: 1 coincidentes; 0 so no PVA; 0 so nos XMLs." in texto
