"""Montagem auxiliar conservadora: nenhum bloco pendente e presumido vazio."""
from src.sped.gerador_xml_blocos_estrutura import (
    montar_blocos_auxiliares_candidatos, memorizar_estrutura_complementar,
)
from src.sped.gerador_xml_estrutura_efd import diagnosticar_estrutura_efd

CNPJ = "68119724000273"
MES = "11/2026"


def declaracoes():
    return {
        "cnpj_empresa": CNPJ, "competencia": MES, "uf": "SP",
        "origem": "DECLARADO_PELO_USUARIO",
        "blocos": {
            "G": {"revisado": True, "situacao": "SEM_CIAP_CONFIRMADO",
                  "referencia": "Balancete do ativo imobilizado"},
            "H": {"revisado": True, "situacao": "SEM_INVENTARIO_EXIGIVEL",
                  "referencia": "Inventario e obrigacoes revisados"},
            "K": {"revisado": True, "situacao": "RCPE_NAO_EXIGIVEL",
                  "referencia": "Parecer de enquadramento RCPE"},
            "1": {"revisado": True, "situacao": "SEM_REGISTROS_ADICIONAIS",
                  "referencia": "Revisao da apuracao de informacoes adicionais"},
        },
    }


def blocos_fiscais():
    return {
        "0": ["|0000|020|", "|0001|1|", "|0990|3|"],
        "C": ["|C001|1|", "|C990|2|"],
        "D": ["|D001|1|", "|D990|2|"],
        "E": ["|E001|1|", "|E990|2|"],
    }


def test_sem_declaracao_nao_inventa_bloqueios_sem_movimento():
    resultado = montar_blocos_auxiliares_candidatos(
        cnpj=CNPJ, competencia=MES, uf="SP",
    )
    assert resultado["blocos_candidatos"] == {"B": ["|B001|1|", "|B990|2|"]}
    assert set(resultado["blocos_nao_montados"]) == {"G", "H", "K", "1"}
    assert resultado["apto_pva"] is False


def test_decisao_de_escriturar_impede_fechar_9():
    d = declaracoes()
    d["blocos"]["H"] = {
        "revisado": True, "situacao": "INVENTARIO_A_ESCRITURAR",
        "referencia": "Inventario de 30 de novembro",
    }
    r = memorizar_estrutura_complementar(
        blocos_fiscais(), cnpj=CNPJ, competencia=MES, uf="SP", declaracoes=d,
    )
    assert r["registros_candidatos"] == []
    assert r["diagnostico_estrutura"] is None
    assert "H" in r["blocos_com_registros_exigidos"]


def test_memoria_integral_somente_apos_revisao_explicita():
    r = memorizar_estrutura_complementar(
        blocos_fiscais(), cnpj=CNPJ, competencia=MES, uf="SP", declaracoes=declaracoes(),
    )
    assert r["registros_candidatos"][0].startswith("|0000|")
    assert r["registros_candidatos"][-1].startswith("|9999|")
    assert r["diagnostico_estrutura"]["total_achados"] == 0
    assert diagnosticar_estrutura_efd(r["registros_candidatos"])["total_achados"] == 0
    assert r["apto_pva"] is False
    assert r["apto_transmitir"] is False


def test_linhas_incompletas_fiscais_bloqueiam():
    base = blocos_fiscais()
    base["E"] = ["|E001|0|", "|E110|", "|E990|4|"]
    r = memorizar_estrutura_complementar(
        base, cnpj=CNPJ, competencia=MES, uf="SP", declaracoes=declaracoes(),
    )
    assert r["registros_candidatos"] == []
    assert r["diagnostico_estrutura"]["total_achados"] >= 1
