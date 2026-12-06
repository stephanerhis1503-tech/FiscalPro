"""Retomada de pre-conferencia XML sem impor preenchimentos ficticios."""
import json
from pathlib import Path
import pytest

from src.sped.gerador_xml_sessao import carregar_estado_teste

CNPJ = "68119724000273"
CHAVE = "31261068119724000192550020000003291349324050"

def escrever(tmp_path: Path, payload: dict) -> Path:
    p = tmp_path / "sessao.json"
    p.write_text(json.dumps(payload), encoding="utf-8")
    return p

def base():
    return {
        "tipo": "SESSAO_GERADOR_SPED_XML",
        "cnpj": CNPJ,
        "competencia": "11/2026",
        "uf": "SP",
        "cadastro_preliminar": {
            "tipo": "CADASTRO_EFD_PRELIMINAR", "cnpj_empresa": CNPJ,
            "competencia": "11/2026", "uf": "SP",
            "cadastro_efd": {
                "razao_social": "EMPRESA DE TESTE", "ie": "162094570117",
                "codigo_municipio": "3550308", "perfil_efd": "B",
                "ind_ativ": "1",
            },
        },
        "datas_entrada": {CHAVE: "09/11/2026"},
        "confirmacoes_apuracao": {
            "cnpj_empresa": CNPJ, "competencia": "11/2026",
            "saldo_credor_anterior_informado": "0.00",
            "creditos_transferencia_por_chave": {CHAVE: "0.00"},
        },
    }

def test_retomada_preserva_zero_e_cadastro(tmp_path: Path):
    estado = carregar_estado_teste(escrever(tmp_path, base()))
    assert estado.cnpj == CNPJ
    assert estado.cadastro.cadastro_efd["ind_ativ"] == "1"
    assert estado.datas_entrada[CHAVE] == "09/11/2026"
    assert estado.confirmacoes.saldo_credor_anterior_informado == "0.00"
    assert estado.confirmacoes.creditos_transferencia_por_chave[CHAVE] == "0.00"
    assert estado.confirmacoes.campos_e110_declarados() == {"VL_SLD_CREDOR_ANT": "0.00"}

def test_retomada_previa_antiga_preserva_nulo_nao_presume_zero(tmp_path: Path):
    payload = base()
    payload["tipo"] = "PREVIA_NAO_TRANSMITIR"
    payload["confirmacoes_apuracao"] = {
        "saldo_credor_anterior_informado": None,
        "creditos_transferencia_por_chave": {},
    }
    payload["documentos"] = [
        {"c100": {"IND_OPER": "0", "CHV_NFE": CHAVE, "DT_E_S": "09112026"}}
    ]
    payload.pop("datas_entrada")
    estado = carregar_estado_teste(escrever(tmp_path, payload))
    assert estado.confirmacoes.saldo_credor_anterior_informado is None
    assert not estado.confirmacoes.creditos_transferencia_por_chave
    assert estado.datas_entrada == {CHAVE: "09/11/2026"}

@pytest.mark.parametrize("mutacao", [
    {"cnpj": "68119724000192"},
    {"competencia": "10/2026"},
    {"uf": "MG"},
])
def test_retomada_rejeita_cadastro_de_outro_estabelecimento(tmp_path: Path, mutacao):
    payload = base()
    payload.update(mutacao)
    with pytest.raises(ValueError):
        carregar_estado_teste(escrever(tmp_path, payload))

def test_retomada_rejeita_data_fora_da_competencia(tmp_path: Path):
    payload = base()
    payload["datas_entrada"] = {CHAVE: "09/10/2026"}
    with pytest.raises(ValueError):
        carregar_estado_teste(escrever(tmp_path, payload))

def test_retomada_rejeita_chave_invalida(tmp_path: Path):
    payload = base()
    payload["datas_entrada"] = {"329": "09/11/2026"}
    with pytest.raises(ValueError):
        carregar_estado_teste(escrever(tmp_path, payload))


def test_retomada_classificacoes_cte_declaradas(tmp_path: Path):
    payload = base()
    chave_cte = "35261103007331007405570011772244331890431970"
    payload["classificacoes_credito_cte"] = {chave_cte: "SEM_CREDITO"}
    estado = carregar_estado_teste(escrever(tmp_path, payload))
    assert estado.classificacoes_credito_cte == {chave_cte: "SEM_CREDITO"}
    assert estado.confirmacoes.saldo_credor_anterior_informado == "0.00"


def test_retomada_classificacao_cte_de_previa_antiga(tmp_path: Path):
    payload = base()
    payload["tipo"] = "PREVIA_NAO_TRANSMITIR"
    chave_cte = "35261103007331007405570011772244331890431970"
    payload["transportes_d100"] = [
        {"chave": chave_cte, "tratamento_credito": "SEM_CREDITO", "d100": {"IND_OPER": "0", "CHV_CTE": chave_cte, "DT_A_P": "27112026"}}
    ]
    estado = carregar_estado_teste(escrever(tmp_path, payload))
    assert estado.classificacoes_credito_cte[chave_cte] == "SEM_CREDITO"
    assert estado.datas_entrada[chave_cte] == "27/11/2026"


def test_retomada_custeio_por_desconto_de_repasse(tmp_path: Path):
    payload = base()
    chave_cte = "35261103007331007405570011772244331890431970"
    payload["custeio_frete_cte_declarado"] = {chave_cte: "DESCONTO_REPASSE_DECLARADO"}
    estado = carregar_estado_teste(escrever(tmp_path, payload))
    assert estado.custeio_frete_cte_declarado == {chave_cte: "DESCONTO_REPASSE_DECLARADO"}


def test_retomada_rejeita_custeio_desconhecido(tmp_path: Path):
    payload = base()
    chave_cte = "35261103007331007405570011772244331890431970"
    payload["custeio_frete_cte_declarado"] = {chave_cte: "PAGO_COMPROVADO"}
    with pytest.raises(ValueError):
        carregar_estado_teste(escrever(tmp_path, payload))

def test_retomada_classificacao_produtos_nf_329(tmp_path: Path):
    payload = base()
    payload["tipos_item_confirmados"] = {CHAVE: {"CAP-488VM": "00", "CAP-489VM": "00"}}
    estado = carregar_estado_teste(escrever(tmp_path, payload))
    assert estado.tipos_item_confirmados[CHAVE] == {"CAP-488VM": "00", "CAP-489VM": "00"}


def test_retomada_recusa_tipo_item_nao_confirmado(tmp_path: Path):
    payload = base()
    payload["tipos_item_confirmados"] = {CHAVE: {"CAP-488VM": "01"}}
    with pytest.raises(ValueError):
        carregar_estado_teste(escrever(tmp_path, payload))


def test_retomada_descricao_unidade_0190_sem_assumir_homologacao(tmp_path: Path):
    payload = base()
    payload["descricoes_unidades_confirmadas"] = {"UNID": "UNIDADE"}
    estado = carregar_estado_teste(escrever(tmp_path, payload))
    assert estado.descricoes_unidades_confirmadas == {"UNID":"UNIDADE"}


def test_retomada_descricao_0190_ainda_revisar_nao_e_confirmacao(tmp_path: Path):
    payload = base()
    payload["descricoes_unidades_confirmadas"] = {"UNID": "REVISAR"}
    with pytest.raises(ValueError):
        carregar_estado_teste(escrever(tmp_path, payload))


def test_retomada_preserva_rascunho_e111_sem_homologar(tmp_path: Path):
    from src.sped.gerador_xml_e111_e116 import preparar_e111_e116
    payload = base()
    payload["confirmacoes_bloco_e"] = {
        "cnpj_empresa": CNPJ, "competencia": "11/2026",
        "origem": "DECLARADO_PELO_USUARIO",
        "ajustes_e111": [{
            "COD_AJ_APUR": "SP020001", "VL_AJ_APUR": "11.00",
            "documentacao_validada": True,
        }],
        "revisao_ajustes_e111_confirmada": False,
        "obrigacoes_e116": [],
        "revisao_obrigacoes_e116_confirmada": False,
    }
    estado = carregar_estado_teste(escrever(tmp_path, payload))
    assert estado.confirmacoes_bloco_e["ajustes_e111"][0]["VL_AJ_APUR"] == "11.00"
    resultado = preparar_e111_e116(
        confirmacoes=estado.confirmacoes_bloco_e, registro_e110={},
        cnpj=CNPJ, competencia="11/2026",
    )
    assert not resultado["registros_e111_candidatos"]
    assert not resultado["apto_pva"]


def test_retomada_rejeita_ajuste_de_outro_periodo(tmp_path: Path):
    payload = base()
    payload["confirmacoes_bloco_e"] = {
        "cnpj_empresa": CNPJ, "competencia": "10/2026",
        "origem": "DECLARADO_PELO_USUARIO",
        "ajustes_e111": [], "obrigacoes_e116": [],
    }
    with pytest.raises(ValueError, match="outro CNPJ ou competencia"):
        carregar_estado_teste(escrever(tmp_path, payload))


def test_retomada_e110_preserva_valores_e_referencias_documentais(tmp_path: Path):
    payload = base()
    payload["confirmacoes_apuracao"]["campos_e110_documentados"] = {
        "VL_TOT_DEBITOS": {
            "valor": "188.50", "referencia": "Relatorio de ICMS novembro 2026",
        },
        "VL_SLD_CREDOR_ANT": {
            "valor": "0.00", "referencia": "EFD anterior validada 10/2026",
        },
    }
    estado = carregar_estado_teste(escrever(tmp_path, payload))
    assert estado.confirmacoes.campos_e110_declarados()["VL_TOT_DEBITOS"] == "188.50"
    assert estado.confirmacoes.campos_e110_com_documentacao() == {
        "VL_TOT_DEBITOS", "VL_SLD_CREDOR_ANT"
    }
    assert estado.confirmacoes.como_dict()["apto_gerar_efd"] is False


def test_retomada_rejeita_e110_documentado_sem_referencia(tmp_path: Path):
    payload = base()
    payload["confirmacoes_apuracao"]["campos_e110_documentados"] = {
        "VL_TOT_CREDITOS": {"valor": "26.86", "referencia": ""},
    }
    with pytest.raises(ValueError, match="referencia documental"):
        carregar_estado_teste(escrever(tmp_path, payload))


def test_retomada_aplicabilidade_bloco_h_com_revisao(tmp_path: Path):
    payload=base()
    payload["confirmacoes_aplicabilidade"]={
        "cnpj_empresa":CNPJ,"competencia":"11/2026","uf":"SP",
        "origem":"DECLARADO_PELO_USUARIO",
        "blocos":{"H":{"revisado":True,"situacao":"INVENTARIO_A_ESCRITURAR",
                       "referencia":"Relatorio inventario novembro 2026"}},
    }
    estado=carregar_estado_teste(escrever(tmp_path,payload))
    assert estado.confirmacoes_aplicabilidade["blocos"]["H"]["situacao"]=="INVENTARIO_A_ESCRITURAR"


def test_retomada_aplicabilidade_rejeita_uf_diferente(tmp_path: Path):
    payload=base()
    payload["confirmacoes_aplicabilidade"]={
        "cnpj_empresa":CNPJ,"competencia":"11/2026","uf":"MG",
        "origem":"DECLARADO_PELO_USUARIO","blocos":{},
    }
    with pytest.raises(ValueError,match="outro CNPJ"):
        carregar_estado_teste(escrever(tmp_path,payload))


def test_retomada_correcoes_cde_documentadas_sem_importar_impostos(tmp_path: Path):
    payload = base()
    payload["correcoes_cde_documentadas"] = {
        "cnpj_empresa": CNPJ, "competencia": "11/2026",
        "origem": "DECLARADO_PELO_USUARIO",
        "itens": [{
            "registro": "D190", "chave": "4" * 44, "indice": 0,
            "campo": "VL_RED_BC", "valor_original": "",
            "valor_corrigido": "0.00",
            "contexto": {"CST_ICMS": "REVISAR_ORIGEM", "CFOP": "2353",
                         "ALIQ_ICMS": ""},
            "referencia_documental": "Documento fiscal de CT-e em novembro",
            "justificativa": "Confirmada ausencia de reducao de base no CT-e",
            "documentacao_validada": True,
        }],
    }
    estado = carregar_estado_teste(escrever(tmp_path, payload))
    assert len(estado.correcoes_cde_documentadas["itens"]) == 1
    assert estado.correcoes_cde_documentadas["itens"][0]["valor_corrigido"] == "0.00"


def test_retomada_recusa_correcao_sem_documentacao(tmp_path: Path):
    payload = base()
    payload["correcoes_cde_documentadas"] = {
        "cnpj_empresa": CNPJ, "competencia": "11/2026",
        "origem": "DECLARADO_PELO_USUARIO",
        "itens": [{
            "registro": "D190", "chave": "4" * 44, "indice": 0,
            "campo": "VL_ICMS", "valor_original": "REVISAR_CREDITO",
            "valor_corrigido": "0.00",
            "contexto": {"CST_ICMS": "REVISAR_ORIGEM", "CFOP": "2353",
                         "ALIQ_ICMS": ""},
            "referencia_documental": "Documento fiscal de CT-e em novembro",
            "justificativa": "Analise do tratamento de credito do CT-e",
            "documentacao_validada": False,
        }],
    }
    with pytest.raises(ValueError, match="confirmacao documental"):
        carregar_estado_teste(escrever(tmp_path, payload))


def test_retomada_preserva_duas_conciliacoes_e110(tmp_path: Path):
    payload = base()
    payload["confirmacoes_apuracao"]["origem"] = "DECLARADO_PELO_USUARIO"
    payload["confirmacoes_apuracao"]["revisao_transferencia_credito"] = {
        "confirmado": True, "referencia": "Conferencia credito transferencia"
    }
    payload["confirmacoes_apuracao"]["conciliacao_documental"] = {
        "confirmado": True, "referencia": "Conferencia das NF e CT-e"
    }
    estado = carregar_estado_teste(escrever(tmp_path, payload))
    declaracao = estado.confirmacoes.como_dict()
    assert declaracao["revisao_transferencia_credito"]["confirmado"] is True
    assert declaracao["conciliacao_documental"]["confirmado"] is True
    assert declaracao["apto_gerar_efd"] is False


def test_retomada_rejeita_flag_solto_de_conciliacao_e110(tmp_path: Path):
    payload = base()
    payload["confirmacoes_apuracao"]["origem"] = "DECLARADO_PELO_USUARIO"
    payload["confirmacoes_apuracao"]["revisao_transferencia_credito"] = {
        "confirmado": True, "referencia": ""
    }
    with pytest.raises(ValueError, match="[Rr]eferencia"):
        carregar_estado_teste(escrever(tmp_path, payload))
