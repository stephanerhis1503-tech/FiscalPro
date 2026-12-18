"""O fechamento deve bloquear saídas enganosamente prontas para PVA."""
from copy import deepcopy
from pathlib import Path

import pytest

from src.sped.gerador_xml_exportacao_integral import (
    preparar_exportacao_integral, formatar_pre_validacao_integral,
    salvar_txt_efd_definitiva,
)
from tests.test_gerador_sped_xml_txt_rascunho import previa
from tests.test_gerador_sped_xml_montagem_integrada import declaracoes


def test_fechar_exportacao_aponta_cst_e110_e_conciliacao():
    p = previa()
    original = deepcopy(p)
    r = preparar_exportacao_integral(p)
    assert r["apto_exportar_efd_definitiva"] is False
    assert r["apto_pva"] is False
    assert r["total_pendencias"] > 0
    codigos = {item["codigo"] for item in r["pendencias"]}
    assert "CONCILIACAO_EXTERNA_PENDENTE" in codigos
    assert "CATALOGO_FISCAL_PENDENTE" in codigos
    assert "ESTRUTURA_INTEGRAL_INCOMPLETA" in codigos
    assert any(x.startswith("CDE_") for x in codigos)
    assert p == original


def test_estrutura_candidata_nao_homologa_e110_ou_completude():
    p = declaracoes(previa())
    r = preparar_exportacao_integral(p)
    assert r["estruturalmente_montado"] is True
    assert r["linhas_estruturais_candidatas"] > 0
    assert r["apto_exportar_efd_definitiva"] is False
    assert any(item["codigo"] == "CONCILIACAO_EXTERNA_PENDENTE"
               for item in r["pendencias"])
    assert any(item["codigo"] == "E110_SEM_DOCUMENTACAO_COMPLETA"
               for item in r["pendencias"])


def test_nao_grava_txt_definitivo_sem_evidencia(tmp_path: Path):
    destino = tmp_path / "SPED_FINAL.txt"
    with pytest.raises(ValueError, match="TXT definitivo indisponivel"):
        salvar_txt_efd_definitiva(previa(), destino)
    assert not destino.exists()


def test_relatorio_nao_contem_uf_inferida_ou_credito_presumido():
    r = preparar_exportacao_integral(previa())
    texto = formatar_pre_validacao_integral(r)
    assert "Fechamento" in texto or "FECHAMENTO" in texto
    assert "Conciliacao completa de NF-e, CT-e e eventos:" in texto
    assert "apto_pva" not in texto


def test_fechamento_resumo_mostra_linhas_fiscais_e_nao_repete_cada_campo():
    p = previa()
    resultado = preparar_exportacao_integral(p)
    assert resultado["linhas_fiscais_parciais"] > 0
    assert resultado["linhas_estruturais_candidatas"] == 0
    assert resultado["resumo_frentes"]["CTE_TRIBUTACAO"] > 0
    assert resultado["resumo_frentes"]["E110_APURACAO"] > 0
    texto = formatar_pre_validacao_integral(resultado)
    assert "Linhas fiscais 0/C/D/E ja montadas:" in texto
    assert "FRENTES PRIORITARIAS:" in texto
    assert "CDE_CAMPO_SEM_CONFIRMACAO" not in texto
    assert "NAO e TXT valido para PVA" in texto
    assert resultado["apto_exportar_efd_definitiva"] is False


def test_estrutura_com_blocos_declarados_preserva_progresso():
    p = declaracoes(previa())
    resultado = preparar_exportacao_integral(p)
    assert resultado["linhas_fiscais_parciais"] > 0
    assert resultado["linhas_estruturais_candidatas"] >= resultado["linhas_fiscais_parciais"]
    assert resultado["resumo_frentes"]["BLOCOS"] >= 0
    assert resultado["apto_pva"] is False


def test_exportacao_pva_teste_possui_apenas_registros_e_bloco9(tmp_path: Path):
    from src.sped.gerador_xml_exportacao_integral import salvar_txt_teste_pva
    from src.sped.gerador_xml_estrutura_efd import diagnosticar_estrutura_efd
    p = declaracoes(previa())
    p["confirmacoes_apuracao"] = {
        "cnpj_empresa": p["cnpj"],
        "competencia": p["competencia"],
        "origem": "DECLARADO_PELO_USUARIO",
        "cod_fin_efd": "0",
        "origem_cod_fin_efd": "DECLARADO_PELO_USUARIO",
        "efd_anterior_recepcionada": False,
    }
    p["cadastro_preliminar"]["dados_complementares"] = {
        "nome_fantasia": "EMPRESA TESTE",
        "cep": "01001000", "logradouro": "RUA TESTE",
        "numero": "12", "bairro": "CENTRO",
        "fone": "", "fax": "", "email": "",
    }
    arquivo = tmp_path / "TESTE_PVA_NAO_TRANSMITIR_68119724000273_11-2026.txt"
    salvo, apontamentos = salvar_txt_teste_pva(p, arquivo)
    assert salvo == arquivo
    assert apontamentos.is_file()
    conteudo = salvo.read_bytes()
    assert conteudo.endswith(b"\r\n")
    assert b"#" not in conteudo
    linhas = conteudo.decode("iso-8859-1").splitlines()
    assert linhas[0].startswith("|0000|")
    assert linhas[0].split("|")[3] == "0"
    assert sum(linha.startswith("|0005|") for linha in linhas) == 1
    assert linhas[-1].startswith("|9999|")
    assert all(x.startswith("|") and x.endswith("|") for x in linhas)
    assert diagnosticar_estrutura_efd(linhas)["total_achados"] == 0
    assert len(linhas) == preparar_exportacao_integral(p)["linhas_estruturais_candidatas"]
    checklist = apontamentos.read_text(encoding="utf-8")
    assert "NAO ASSINAR. NAO TRANSMITIR." in checklist
    assert "PVA" in checklist
    assert p["apto_gerar_txt"] is False


def test_exportacao_pva_teste_rejeita_arquivo_sem_identificacao(tmp_path: Path):
    from src.sped.gerador_xml_exportacao_integral import salvar_txt_teste_pva
    destino = tmp_path / "SPED_FINAL.txt"
    with pytest.raises(ValueError, match="TESTE_PVA_NAO_TRANSMITIR"):
        salvar_txt_teste_pva(declaracoes(previa()), destino)
    assert not destino.exists()


def test_exportacao_pva_teste_sem_blocos_revisados_nao_gera_arquivo(tmp_path: Path):
    from src.sped.gerador_xml_exportacao_integral import salvar_txt_teste_pva
    destino = tmp_path / "TESTE_PVA_NAO_TRANSMITIR_RASCUNHO.txt"
    with pytest.raises(ValueError, match="Estrutura integral ainda nao montada"):
        salvar_txt_teste_pva(previa(), destino)
    assert not destino.exists()


def test_txt_pva_rejeita_cod_fin_vazio_sem_gravar(tmp_path: Path):
    from src.sped.gerador_xml_exportacao_integral import salvar_txt_teste_pva
    p = declaracoes(previa())
    destino = tmp_path / "TESTE_PVA_NAO_TRANSMITIR_COD_FIN.txt"
    with pytest.raises(ValueError, match="0000.COD_FIN nao confirmado"):
        salvar_txt_teste_pva(p, destino)
    assert not destino.exists()
    assert not destino.with_name(destino.stem + "_PENDENCIAS.txt").exists()


def test_txt_pva_rejeita_cod_fin_divergente_ou_fora_periodo(tmp_path: Path):
    from src.sped.gerador_xml_exportacao_integral import salvar_txt_teste_pva
    p = declaracoes(previa())
    p["confirmacoes_apuracao"] = {
        "cnpj_empresa": p["cnpj"],
        "competencia": "10/2026",
        "origem": "DECLARADO_PELO_USUARIO",
        "cod_fin_efd": "1",
        "origem_cod_fin_efd": "DECLARADO_PELO_USUARIO",
        "efd_anterior_recepcionada": True,
    }
    caminho = tmp_path / "TESTE_PVA_NAO_TRANSMITIR_COD_FIN_INVALIDO.txt"
    with pytest.raises(ValueError, match="outro CNPJ ou competencia"):
        salvar_txt_teste_pva(p, caminho)
    assert not caminho.exists()


def test_txt_teste_sem_0005_nao_grava_arquivo(tmp_path: Path):
    from src.sped.gerador_xml_exportacao_integral import salvar_txt_teste_pva
    p = declaracoes(previa())
    p["confirmacoes_apuracao"] = {
        "cnpj_empresa": p["cnpj"],
        "competencia": p["competencia"],
        "origem": "DECLARADO_PELO_USUARIO",
        "cod_fin_efd": "0",
        "origem_cod_fin_efd": "DECLARADO_PELO_USUARIO",
        "efd_anterior_recepcionada": False,
    }
    caminho = tmp_path / "TESTE_PVA_NAO_TRANSMITIR_SEM_0005.txt"
    with pytest.raises(ValueError, match="Registro 0005 obrigatorio"):
        salvar_txt_teste_pva(p, caminho)
    assert not caminho.exists()


def test_fechamento_explica_bloco_1_marcado_a_escriturar():
    p = declaracoes(previa())
    p["confirmacoes_aplicabilidade"]["blocos"]["1"]["situacao"] = (
        "REGISTROS_ADICIONAIS_A_ESCRITURAR"
    )
    resultado = preparar_exportacao_integral(p)
    assert resultado["linhas_estruturais_candidatas"] == 0
    assert any(
        "marcado A ESCRITURAR" in motivo
        for motivo in resultado["motivos_estrutura"]
    )
    texto = formatar_pre_validacao_integral(resultado)
    assert "POR QUE A ESTRUTURA NAO FOI MONTADA:" in texto
    assert "A revisao do 1010 nao" in texto
    assert resultado["linhas_fiscais_parciais"] > 0


def test_fechamento_explica_bloco_1_sem_indicadores_salvos():
    p = declaracoes(previa())
    bloco1 = p["confirmacoes_aplicabilidade"]["blocos"]["1"]
    bloco1["situacao"] = "REGISTROS_ADICIONAIS_A_ESCRITURAR"
    bloco1.pop("indicadores_1010", None)
    resultado = preparar_exportacao_integral(p)
    assert any("13 respostas S/N" in x for x in resultado["motivos_estrutura"])


def test_fechamento_reutiliza_prechecagem_campos_em_lote():
    p = previa()
    relatorio = preparar_exportacao_integral(p)
    campos = relatorio["campos_pva_em_lote"]
    assert campos["C100.IND_PGTO"] >= 1
    assert campos["C100.IND_FRT"] >= 1
    assert campos["D190.CST_ICMS"] >= 1
    painel = formatar_pre_validacao_integral(relatorio)
    assert "CONTROLE PVA EM LOTE" in painel
    assert "C100.IND_PGTO" in painel
    assert "E310/E316:" in painel


def test_fechamento_contabiliza_c170_suprimido_sem_apagar_json():
    p = previa()
    p["documentos"][1]["c170"] = [{
        "NUM_ITEM": "1", "COD_ITEM": "CAP-001",
        "QTD": "1", "UNID": "UNID", "VL_ITEM": "129.99",
    }]
    relatorio = preparar_exportacao_integral(p)
    assert relatorio["c170_emissao_propria_suprimidos_txt"] == 1
    assert p["documentos"][1]["c170"][0]["COD_ITEM"] == "CAP-001"


def test_fechamento_reconta_d190_apos_correcoes_documentadas():
    from src.sped.gerador_xml_correcoes_cde import criar_correcao_cde
    p = previa()
    # A amostra possui um D190 com CST pendente. A chave e ancorada
    # explicitamente para a correcao documental.
    p["transportes_d100"][0]["chave"] = "3" * 44
    d = p["transportes_d100"][0]["d190"][0]
    assert d["CST_ICMS"].startswith("REVISAR")
    antes = preparar_exportacao_integral(p)
    assert antes["campos_pva_em_lote"]["D190.CST_ICMS"] == 1
    item = criar_correcao_cde(
        p, registro="D190", chave="3" * 44, indice=0,
        campo="CST_ICMS", valor="000",
        referencia="CT-e conferido, CST documentado conforme XML",
        justificativa="Preenchimento do CST apos revisao fiscal do CT-e",
    )
    p["correcoes_cde_documentadas"] = {
        "cnpj_empresa": p["cnpj"], "competencia": p["competencia"],
        "origem": "DECLARADO_PELO_USUARIO", "itens": [item],
    }
    depois = preparar_exportacao_integral(p)
    assert "D190.CST_ICMS" not in depois["campos_pva_em_lote"]
    assert depois["correcoes_cde_declaradas"] == 1
    assert depois["correcoes_cde_aplicadas"] == 1
    assert depois["correcoes_cde_bloqueadas"] == 0
    # A correcao nao altera dados originais de XML na previa.
    assert p["transportes_d100"][0]["d190"][0]["CST_ICMS"].startswith("REVISAR")
    assert "1 aplicadas" in formatar_pre_validacao_integral(depois)

def test_pva_rapido_separa_campos_fiscais_de_requisitos_exportacao():
    from src.sped.gerador_xml_exportacao_integral import (
        conferir_requisitos_teste_pva, formatar_requisitos_teste_pva,
    )
    p = declaracoes(previa())
    p["confirmacoes_apuracao"] = {
        "cnpj_empresa": p["cnpj"], "competencia": p["competencia"],
        "origem": "DECLARADO_PELO_USUARIO", "cod_fin_efd": "0",
        "origem_cod_fin_efd": "DECLARADO_PELO_USUARIO",
        "efd_anterior_recepcionada": False,
    }
    p["cadastro_preliminar"]["dados_complementares"] = {
        "nome_fantasia": "EMPRESA TESTE",
        "cep": "01001000", "logradouro": "RUA TESTE",
        "numero": "12", "bairro": "CENTRO",
        "fone": "", "fax": "", "email": "",
    }
    original = deepcopy(p)
    rel = preparar_exportacao_integral(p)
    diagnostico = conferir_requisitos_teste_pva(p, rel)
    assert diagnostico["pode_gerar_txt_teste"] is True
    assert diagnostico["acoes_para_exportar"] == []
    assert diagnostico["apto_transmitir"] is False
    assert diagnostico["pendencias_fiscais_nao_bloqueiam_teste"] > 0
    assert "NAO TRANSMITIR" in formatar_requisitos_teste_pva(diagnostico)
    assert p == original


def test_pva_rapido_aponta_somente_cod_fin_0005_e_estrutura():
    from src.sped.gerador_xml_exportacao_integral import (
        conferir_requisitos_teste_pva,
    )
    p = previa()
    inicial = deepcopy(p)
    resultado = conferir_requisitos_teste_pva(p)
    assert resultado["pode_gerar_txt_teste"] is False
    texto = "\n".join(resultado["acoes_para_exportar"])
    assert "estrutura" in texto.lower() or "Montagem integral" in texto
    assert "COD_FIN" in texto
    assert "0005" in texto
    assert p == inicial
