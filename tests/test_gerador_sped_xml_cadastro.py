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


def test_registro_0100_todos_os_campos_e_zeros_iniciais_preservados():
    # Dados sinteticos; nunca gravar CPF/CNPJ/contatos reais no repositorio.
    dados = exemplo()
    dados["cadastro_efd"].update({
        "nome_contador": "CONTABILISTA EXEMPLO",
        "cpf_contador": "529.982.247-25",
        "crc_contador": "000123",
        "cnpj_escritorio": "11.222.333/0001-81",
        "cep_contador": "39800-015",
        "endereco_contador": "RUA EXEMPLO",
        "numero_contador": "517",
        "complemento_contador": "SALA 1",
        "bairro_contador": "CENTRO",
        "fone_contador": "(33) 4042-3737",
        "fax_contador": "(33) 4042-3737",
        "email_contador": "exemplo@contabilidade.test",
        "codigo_municipio_contador": "3168606",
    })
    cadastro = CadastroEFDPreliminar.de_dict(dados)
    previa = cadastro.previa_registro_0100()
    assert previa["REG"] == "0100"
    assert previa["CRC"] == "000123"
    assert previa["CPF"] == "52998224725"
    assert previa["CNPJ"] == "11222333000181"
    assert previa["COD_MUN"] == "3168606"
    assert previa["CEP"] == "39800015"
    assert previa["FONE"] == "3340423737"
    assert len(previa) == 15  # REG + 14 campos do 0100


def test_cpf_contador_digito_incorreto_rejeitado():
    dados = exemplo()
    dados["cadastro_efd"]["cpf_contador"] = "52998224726"
    with pytest.raises(ValueError):
        CadastroEFDPreliminar.de_dict(dados)


def test_cnpj_escritorio_digito_incorreto_rejeitado():
    dados = exemplo()
    dados["cadastro_efd"]["cnpj_escritorio"] = "11222333000182"
    with pytest.raises(ValueError):
        CadastroEFDPreliminar.de_dict(dados)


def test_municipio_contador_independente_do_municipio_filial():
    dados = exemplo()
    dados["cadastro_efd"]["codigo_municipio_contador"] = "3168606"
    cadastro = CadastroEFDPreliminar.de_dict(dados)
    assert cadastro.cadastro_efd["codigo_municipio"] == "3550308"
    assert cadastro.previa_registro_0100()["COD_MUN"] == "3168606"
