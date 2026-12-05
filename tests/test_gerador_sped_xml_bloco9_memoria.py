"""Conferencia dos totalizadores preliminares do Bloco 9."""
import pytest
from src.sped.gerador_xml_bloco9_memoria import memorizar_bloco_9


def test_bloco9_conta_proprios_totalizadores_e_linhas():
    base = ["|0000|020|", "|0001|0|", "|0990|3|",
            "|C001|0|", "|C100|1|", "|C990|3|"]
    memoria = memorizar_bloco_9(base)
    assert memoria["quantidades_por_registro"]["C100"] == 1
    assert memoria["quantidades_por_registro"]["9900"] == 10
    assert "|9900|9900|10|" in memoria["linhas_9900"]
    assert memoria["candidato_bloco_9"][-2] == "|9990|12|"
    assert memoria["candidato_bloco_9"][-1] == "|9999|19|"
    assert memoria["apto_pva"] is False


def test_bloco9_reconhece_registros_repetidos():
    memoria = memorizar_bloco_9(["|C001|0|", "|C100|1|", "|C100|2|", "|C990|4|"])
    assert "|9900|C100|2|" in memoria["linhas_9900"]


@pytest.mark.parametrize("linhas", [
    ["# AVISO"],
    ["|9999|1|"],
    ["|C100|sem delimitador"],
    ["|C100|ok|", 17],
])
def test_bloco9_rejeita_entrada_invalida(linhas):
    with pytest.raises(ValueError):
        memorizar_bloco_9(linhas)


def test_bloco9_nao_aceita_string_como_sequencia():
    with pytest.raises(ValueError):
        memorizar_bloco_9("|C001|0|")
