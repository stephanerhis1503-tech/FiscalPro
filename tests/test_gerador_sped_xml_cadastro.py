"""Regressao do cadastro preliminar 0000/0100 de filial SP."""
import json
import pytest
from src.sped.gerador_xml_cadastro import CadastroEFDPreliminar


def exemplo():
    return {
        "tipo": "CADASTRO_EFD_PRELIMINAR",
        "cnpj_empresa": "68119724000273",
        "competencia": "11/2026",
        "uf": "SP",
        "fonte": "COMPROVANTES_CNPJ_E_IE_ENVIADOS_PELO_USUARIO",
        "cadastro_efd": {
            "razao_social": "ROTA SPORTIVA LTDA",
            "ie": "162094570117",
            "codigo_municipio": "3550308",
        },
        "dados_complementares": {
            "nome_fantasia": "ROTA SPORTIVA",
            "cnae_principal": "4541206",
            "cep": "05275000",
            "bairro": "JARDIM JARAGUA",
        },
    }


def test_documentos_filial_sp_preparam_parte_do_0000_sem_contador():
    cadastro = CadastroEFDPreliminar.de_dict(exemplo())
    assert cadastro.cnpj_empresa == "68119724000273"
    assert cadastro.cadastro_efd["ie"] == "162094570117"
    assert cadastro.cadastro_efd["codigo_municipio"] == "3550308"
    assert "perfil_efd" not in cadastro.cadastro_efd
    assert "nome_contador" not in cadastro.cadastro_efd
    assert "ind_ativ" not in cadastro.cadastro_efd


def test_exporta_e_importa_sem_inventar_perfil_e_atividade(tmp_path):
    cadastro = CadastroEFDPreliminar.de_dict(exemplo())
    path = cadastro.salvar_json(tmp_path / "cadastro.json")
    restaurado = CadastroEFDPreliminar.carregar_json(path)
    assert restaurado.cadastro_efd == cadastro.cadastro_efd
    dados = json.loads(path.read_text(encoding="utf-8"))
    assert dados["status"] == "PENDENTE_VALIDACAO_EFD_PVA"
    assert "perfil_efd" not in dados["cadastro_efd"]


@pytest.mark.parametrize("campo,valor", [
    ("ie", "123"),
    ("codigo_municipio", "123"),
    ("perfil_efd", "D"),
    ("ind_ativ", "9"),
])
def test_dados_cadastrais_invalidos_rejeitados(campo, valor):
    dados = exemplo()
    dados["cadastro_efd"][campo] = valor
    with pytest.raises(ValueError):
        CadastroEFDPreliminar.de_dict(dados)


def test_uf_divergente_municipio_sp_nao_permitido():
    dados = exemplo()
    dados["cadastro_efd"]["codigo_municipio"] = "3106200"
    with pytest.raises(ValueError):
        CadastroEFDPreliminar.de_dict(dados)


def test_json_generico_nao_pode_ser_importado_como_cadastro():
    with pytest.raises(ValueError):
        CadastroEFDPreliminar.de_dict({"cnpj_empresa": "68119724000273"})
