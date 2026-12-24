"""Cancelamento comprovado atua apos C/D, sem apagar a memoria nem apropriar ICMS."""
from copy import deepcopy
import json

import pytest

from src.sped.gerador_xml_cancelamento_cte import (
    aplicar_cancelamentos_cte, importar_cancelamento_cte_documentado,
    registrar_cancelamento_cte, validar_cancelamentos_cte,
)
from src.sped.gerador_xml_correcoes_cde import aplicar_correcoes_cde, criar_correcao_cde


CNPJ = "00000000000000"
CHAVE = "35261200000000000001570010000000011000000000"
NFE = "35261200000000000000550020000000011000000000"
REFERENCIA = "Consulta ficticia para teste: cancelamento em 15/12/2026 10:05:00; imagem conferida"


def _cte(numero=1):
    # Identificadores e valores inteiramente ficticios para testes.
    # O lote exercita a preservacao de centenas de correcoes independentes.
    chave = f"3526120000000000000157001{numero:09d}1000000000"
    return {
        "chave": chave, "icms_destacado_xml": "1.20",
        "tratamento_credito": "NAO_CLASSIFICADO", "nfe_referenciadas": [NFE],
        "d100": {
            "REG": "D100", "IND_OPER": "0", "IND_EMIT": "1",
            "COD_MOD": "57", "COD_SIT": "00", "SER": "1",
            "NUM_DOC": str(numero), "CHV_CTE": chave, "DT_DOC": "15122026",
            "DT_A_P": "15122026", "VL_DOC": "10.00", "VL_SERV": "10.00",
            "VL_BC_ICMS": "REVISAR_CREDITO", "VL_ICMS": "REVISAR_CREDITO",
            "COD_PART": "00000000000001", "IND_FRT": "1", "TP_CTE": "0",
            "COD_MUN_ORIG": "3550308", "COD_MUN_DEST": "3509502",
        },
        "d190": [{
            "REG": "D190", "CST_ICMS": "REVISAR_ORIGEM", "CFOP": "1353",
            "ALIQ_ICMS": "12.00", "VL_OPR": "10.00", "VL_RED_BC": "",
            "VL_BC_ICMS": "REVISAR_CREDITO", "VL_ICMS": "REVISAR_CREDITO",
            "CST_ORIGINAL_XML": "00", "BASE_ICMS_XML": "10.00",
            "ICMS_DESTACADO_XML": "1.20",
        }],
    }


def _previa(quantidade=2):
    return {
        "cnpj": CNPJ, "competencia": "12/2026", "uf": "SP",
        "documentos": [{"chave": NFE, "c100": {"COD_SIT": "02"}, "c190": []}],
        "transportes_d100": [_cte(1 + n) for n in range(quantidade)],
        "confirmacoes_apuracao": {"credito_cte_apropriado": None},
        "memoria_pre_apuracao_e110": {"registro_e110": {"VL_TOT_DEBITOS": "100.00"}},
        "confirmacoes_bloco_e": {"itens_e111": [], "itens_e116": []},
    }


def _registrar(p, **kwargs):
    return registrar_cancelamento_cte(
        p, chave=kwargs.pop("chave", CHAVE),
        data_cancelamento=kwargs.pop("data_cancelamento", "15/12/2026 10:05:00"),
        referencia=kwargs.pop("referencia", REFERENCIA),
        documentacao_validada=kwargs.pop("documentacao_validada", True), **kwargs,
    )


def _correcoes(p):
    itens = []
    for doc in p["transportes_d100"]:
        for registro, campo, valor in (
            ("D190", "CST_ICMS", "000"),
            ("D190", "VL_BC_ICMS", "10.00"),
            ("D190", "VL_ICMS", "1.20"),
            ("D190", "VL_RED_BC", "0.00"),
            ("D100", "VL_BC_ICMS", "10.00"),
            ("D100", "VL_ICMS", "1.20"),
        ):
            itens.append(criar_correcao_cde(
                p, registro=registro, chave=doc["chave"], indice=0,
                campo=campo, valor=valor,
                referencia="Conferencia documental dos valores XML",
                justificativa="Campos conferidos na origem do documento",
            ))
    return {"cnpj_empresa": CNPJ, "competencia": "12/2026",
            "origem": "DECLARADO_PELO_USUARIO", "itens": itens}


def _manifesto(**kwargs):
    return {
        "tipo": "CANCELAMENTO_CTE_DOCUMENTADO", "cnpj_empresa": CNPJ,
        "competencia": "12/2026", "origem": "DECLARADO_PELO_USUARIO",
        "chave": CHAVE, "data_cancelamento": "15/12/2026 10:05:00",
        "referencia": REFERENCIA, "protocolo_cancelamento": "",
        "documentacao_validada": True, **kwargs,
    }


def test_registra_evidencia_com_ancora_sem_inventar_protocolo_ou_alterar_origem():
    p = _previa()
    original = deepcopy(p)
    declaracao = _registrar(p)
    item = declaracao["itens"][0]
    assert p == original
    assert item["chave"] == CHAVE
    assert item["data_cancelamento"] == "15/12/2026 10:05:00"
    assert item["protocolo_cancelamento"] == ""
    assert item["contexto"]["DT_DOC"] == "15122026"
    assert not {"VL_ICMS", "VL_BC_ICMS", "CST_ICMS", "CFOP"} & set(item["contexto"])


def test_lote_200_preserva_1200_correcoes_outros_documentos_e_e110():
    p = _previa(200)
    p["correcoes_cde_documentadas"] = _correcoes(p)
    antes, resultado_antes = aplicar_correcoes_cde(p, p["correcoes_cde_documentadas"])
    p["cancelamentos_cte_documentados"] = _registrar(p)
    original = deepcopy(p)
    copia, resultado = aplicar_correcoes_cde(p, p["correcoes_cde_documentadas"])
    assert p == original
    assert resultado_antes["quantidade_aplicadas"] == resultado["quantidade_aplicadas"] == 1200
    assert resultado["quantidade_bloqueadas"] == 0
    assert len(copia["correcoes_cde_documentadas"]["itens"]) == 1200
    assert len(copia["transportes_d100"]) == 200
    doc = copia["transportes_d100"][0]
    assert doc["d100"] == {
        "REG": "D100", "IND_OPER": "0", "IND_EMIT": "1", "COD_MOD": "57",
        "COD_SIT": "02", "SER": "1", "SUB": "", "NUM_DOC": "1",
        "CHV_CTE": CHAVE,
    }
    assert doc["d190"] == []
    assert doc["d100_antes_cancelamento"] == antes["transportes_d100"][0]["d100"]
    assert doc["d190_antes_cancelamento"] == antes["transportes_d100"][0]["d190"]
    assert doc["icms_destacado_xml"] == "1.20"
    assert doc["tratamento_credito"] == "NAO_CLASSIFICADO"
    assert copia["transportes_d100"][1:] == antes["transportes_d100"][1:]
    for campo in ("documentos", "confirmacoes_apuracao", "memoria_pre_apuracao_e110", "confirmacoes_bloco_e"):
        assert copia[campo] == original[campo]
    diagnostico = resultado["cancelamentos_cte"]
    assert diagnostico["quantidade_aplicadas"] == 1
    assert diagnostico["aplicadas"][0]["icms_d190_antes_cancelamento"] == "1.20"
    assert diagnostico["altera_e110"] is False


def test_nao_deduz_cancelamento_de_nfe_cancelada_ou_sem_credito():
    p = _previa()
    p["transportes_d100"][0]["tratamento_credito"] = "SEM_CREDITO"
    copia, diagnostico = aplicar_cancelamentos_cte(p)
    assert copia == p
    assert diagnostico["quantidade_aplicadas"] == 0
    assert copia["transportes_d100"][0]["d100"]["COD_SIT"] == "00"


@pytest.mark.parametrize("alteracoes", [
    {"documentacao_validada": False},
    {"referencia": ""},
    {"referencia": "Arquivo\nsem consulta"},
    {"data_cancelamento": "14/12/2026"},
    {"data_cancelamento": "01/01/2027"},
    {"data_cancelamento": "31/02/2026"},
    {"data_cancelamento": "15/12/2026 25:05:34"},
    {"chave": "3" * 44},
    {"protocolo_cancelamento": "nao sei"},
])
def test_rejeita_evidencia_insuficiente_chave_invalida_ou_cancelamento_fora_do_escopo(alteracoes):
    with pytest.raises(ValueError):
        _registrar(_previa(), **alteracoes)


@pytest.mark.parametrize("campo,valor", [
    ("cnpj_empresa", "00000000000002"),
    ("competencia", "11/2026"),
    ("origem", "AUTOMATICO"),
])
def test_rejeita_estado_de_outro_estabelecimento_periodo_ou_origem(campo, valor):
    d = _registrar(_previa())
    d[campo] = valor
    with pytest.raises(ValueError):
        validar_cancelamentos_cte(cnpj=CNPJ, competencia="12/2026", declaracoes=d)


def test_rejeita_ancora_adulterada_e_declaracao_duplicada():
    d = _registrar(_previa())
    d["itens"][0]["contexto"]["NUM_DOC"] = "999"
    with pytest.raises(ValueError, match="Numero ou serie"):
        validar_cancelamentos_cte(cnpj=CNPJ, competencia="12/2026", declaracoes=d)
    d = _registrar(_previa())
    d["itens"].append(deepcopy(d["itens"][0]))
    with pytest.raises(ValueError, match="duplicado"):
        validar_cancelamentos_cte(cnpj=CNPJ, competencia="12/2026", declaracoes=d)


@pytest.mark.parametrize("mudanca", ["ausente", "duplicado", "data_alterada", "identidade_divergente"])
def test_nao_aplica_cancelamento_se_a_origem_atual_nao_corresponde(mudanca):
    p = _previa()
    p["cancelamentos_cte_documentados"] = _registrar(p)
    if mudanca == "ausente":
        p["transportes_d100"].pop(0)
    elif mudanca == "duplicado":
        p["transportes_d100"].append(deepcopy(p["transportes_d100"][0]))
    elif mudanca == "data_alterada":
        p["transportes_d100"][0]["d100"]["DT_DOC"] = "08122026"
    else:
        p["transportes_d100"][0]["d100"]["CHV_CTE"] = _cte(2)["chave"]
    original = deepcopy(p)
    with pytest.raises(ValueError):
        aplicar_cancelamentos_cte(p)
    assert p == original


def test_importacao_mescla_sem_restaurar_previa_ou_apuracao_e_repeticao_e_inofensiva(tmp_path):
    p = _previa()
    p["correcoes_cde_documentadas"] = _correcoes(p)
    segunda = p["transportes_d100"][1]["chave"]
    p["cancelamentos_cte_documentados"] = _registrar(p, chave=segunda)
    original = deepcopy(p)
    caminho = tmp_path / "cancelamento.json"
    caminho.write_text(json.dumps(_manifesto()), encoding="utf-8")
    d = importar_cancelamento_cte_documentado(p, caminho)
    assert p == original
    assert [i["chave"] for i in d["itens"]] == [segunda, CHAVE]
    p["cancelamentos_cte_documentados"] = d
    assert importar_cancelamento_cte_documentado(p, caminho) == d
    caminho.write_text(json.dumps(_manifesto(data_cancelamento="16/12/2026")), encoding="utf-8")
    with pytest.raises(ValueError, match="diferente"):
        importar_cancelamento_cte_documentado(p, caminho)


@pytest.mark.parametrize("alteracoes", [
    {"cnpj_empresa": "00000000000002"},
    {"competencia": "11/2026"},
    {"tipo": "PREVIA_NAO_TRANSMITIR"},
    {"confirmacoes_apuracao": {"VL_TOT_CREDITOS": "55.00"}},
    {"documentacao_validada": False},
])
def test_importacao_rejeita_arquivo_estranho_e_valores_fiscais(tmp_path, alteracoes):
    caminho = tmp_path / "cancelamento.json"
    caminho.write_text(json.dumps(_manifesto(**alteracoes)), encoding="utf-8")
    with pytest.raises(ValueError):
        importar_cancelamento_cte_documentado(_previa(), caminho)


def test_importacao_limita_tamanho_e_rejeita_json_invalido(tmp_path):
    caminho = tmp_path / "cancelamento.json"
    caminho.write_text("x" * (256 * 1024 + 1), encoding="utf-8")
    with pytest.raises(ValueError, match="256 KB"):
        importar_cancelamento_cte_documentado(_previa(), caminho)
    caminho.write_text("<eventoCTe/>", encoding="utf-8")
    with pytest.raises(ValueError, match="JSON valido"):
        importar_cancelamento_cte_documentado(_previa(), caminho)


def test_correcao_cde_bloqueada_nao_e_ocultada_pelo_cancelamento():
    p = _previa()
    p["correcoes_cde_documentadas"] = _correcoes(p)
    p["cancelamentos_cte_documentados"] = _registrar(p)
    p["transportes_d100"][0]["d190"][0]["ALIQ_ICMS"] = "7.00"
    _, diagnostico = aplicar_correcoes_cde(p, p["correcoes_cde_documentadas"])
    assert diagnostico["quantidade_bloqueadas"] == 4
    assert diagnostico["cancelamentos_cte"]["quantidade_aplicadas"] == 1


def test_cancelamento_de_campos_pendentes_nao_inventa_icms_zero():
    p = _previa()
    p["cancelamentos_cte_documentados"] = _registrar(p)
    copia, diagnostico = aplicar_cancelamentos_cte(p)
    assert copia["transportes_d100"][0]["d190"] == []
    assert diagnostico["aplicadas"][0]["icms_d190_antes_cancelamento"] is None
    assert diagnostico["aplicadas"][0]["icms_destacado_xml"] == "1.20"


def test_reaplicacao_na_memoria_tratada_e_idempotente_com_evidencia_preservada():
    p = _previa()
    p["cancelamentos_cte_documentados"] = _registrar(p)
    primeira, diagnostico = aplicar_cancelamentos_cte(p)
    segunda, diagnostico_repetido = aplicar_cancelamentos_cte(primeira)
    assert segunda == primeira
    assert diagnostico_repetido == diagnostico


@pytest.mark.parametrize("mudanca", ["icms", "campo_extra", "filho", "evidencia", "ancora", "sem_backup"])
def test_reaplicacao_rejeita_memoria_cancelada_alterada(mudanca):
    p = _previa()
    p["cancelamentos_cte_documentados"] = _registrar(p)
    copia, _ = aplicar_cancelamentos_cte(p)
    doc = copia["transportes_d100"][0]
    if mudanca == "icms":
        doc["d100"]["VL_ICMS"] = "1.20"
    elif mudanca == "campo_extra":
        doc["d100"]["COD_PART"] = ""
    elif mudanca == "filho":
        doc["d190"] = deepcopy(p["transportes_d100"][0]["d190"])
    elif mudanca == "evidencia":
        doc["cancelamento_cte_aplicado"]["referencia"] = "Outra consulta sem conferencia"
    elif mudanca == "ancora":
        doc["d100_antes_cancelamento"]["DT_DOC"] = "08122026"
    else:
        doc.pop("d100_antes_cancelamento")
    with pytest.raises(ValueError, match="foi alterado"):
        aplicar_cancelamentos_cte(copia)
