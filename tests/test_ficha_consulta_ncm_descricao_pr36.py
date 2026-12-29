"""Regressao de consulta com NCM conhecido e descricao comercial explicita."""
from src.ui.janela_ficha_tributaria import JanelaFichaTributaria


def test_ncm_e_descricao_comercial_explicitos_na_ficha():
    assert JanelaFichaTributaria._ncm_com_descricao_explicita(
        "85365090 | CHAVE DE LUZ COM 10 FIOS TITAN150 FAN150"
    ) == ("85365090", "CHAVE DE LUZ COM 10 FIOS TITAN150 FAN150")


def test_consulta_por_descricao_nao_vira_ncm_sem_escolha():
    assert JanelaFichaTributaria._ncm_com_descricao_explicita(
        "CHAVE DE LUZ COM 10 FIOS TITAN150 FAN150"
    ) is None


def test_ncm_simples_e_consultas_incompletas_nao_acionam_atalho():
    assert JanelaFichaTributaria._ncm_com_descricao_explicita("85365090") is None
    assert JanelaFichaTributaria._ncm_com_descricao_explicita("85365090 | ") is None
    assert JanelaFichaTributaria._ncm_com_descricao_explicita(
        "87141000 | CABO DO FREIO"
    ) == ("87141000", "CABO DO FREIO")
