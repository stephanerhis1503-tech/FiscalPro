"""Conferencia ML por envio explicito: evidencias, nao apropriacao ICMS."""
from decimal import Decimal
from types import SimpleNamespace
import xml.etree.ElementTree as ET

from openpyxl import Workbook

from src.sped.gerador_xml_frete_ml import (
    extrair_ids_envio_nfe, ler_envios_conciliacao_ml,
    conciliar_fretes_ml, formatar_painel_fretes_ml,
)

CHAVE_159 = "35261168119724000273550020000001591442085802"
CHAVE_127 = "35261168119724000273550020000001271456130194"


def arquivo_ml(tmp_path):
    wb = Workbook()
    ws = wb.active
    ws.title = "DAILY_CONCILIATION"
    ws.append(["Relatorio de vendas"])
    ws.append(["Operacao", "Envio"])
    ws.append([
        "Data da operação", "Número da operação", "Tipo de operação",
        "Status da operação", "Data da venda", "SKU",
        "Número do envio", "Envio pago pelo vendedor",
    ])
    ws.append(["30/11/2026", "2001", "Venda", "Pago", "29/11/2026",
               "CAP-490PT", "48673571926", 0])
    ws.append(["30/11/2026", "2001", "Venda", "Pago", "29/11/2026",
               "CAP-490PT", "48673571926", 26.05])
    ws.append(["26/11/2026", "2002", "Venda", "Pago", "25/11/2026",
               "CAP-489BC", "48628010769", 26.05])
    ws.append(["30/11/2026", "2003", "Venda", "Cancelado", "30/11/2026",
               "CAP-490PT", "48679999991", 26.05])
    p = tmp_path / "mercado_livre.xlsx"
    wb.save(p)
    return p


def documento(chave, numero, envio, sku):
    return SimpleNamespace(
        chave=chave,
        c100={"IND_OPER": "1", "COD_MOD": "55", "NUM_DOC": numero},
        ids_envio_ml=[envio] if envio else [],
        codigos_itens_xml=[sku],
    )


def previa(sem_id=False):
    d159 = documento(CHAVE_159, "159", "48673571926", "CAP-490PT")
    d127 = documento(CHAVE_127, "127", "" if sem_id else "48628010769", "CAP-489BC")
    cte127 = SimpleNamespace(
        chave="35261103007331007405570011772244331890431970",
        nfe_referenciadas=[CHAVE_127],
        d100={"NUM_DOC": "177224433", "VL_DOC": "26.05",
              "VL_ICMS": "REVISAR_CREDITO"},
        d190=[{"CST_ICMS": "REVISAR_ORIGEM", "VL_ICMS": "REVISAR_CREDITO"}],
    )
    return SimpleNamespace(
        cnpj="68119724000273", documentos=[d159, d127],
        transportes_d100=[cte127],
    )


def test_extrai_envio_explicito_sem_inferir_chave_ou_pedido():
    inf = ET.fromstring(
        "<infNFe><infAdic><infCpl>"
        "NFe Ref.: 35261168119724000273550020000001591442085802; "
        "external_id: SALE-sale-48673571926-1-OLSS"
        "</infCpl></infAdic></infNFe>"
    )
    assert extrair_ids_envio_nfe(inf) == ["48673571926"]
    sem = ET.fromstring(
        "<infNFe><infAdic><infCpl>"
        "Pedido 48673571926, NFe Ref.: 35261168119724000273550020000001591442085802"
        "</infCpl></infAdic></infNFe>"
    )
    assert extrair_ids_envio_nfe(sem) == []


def test_duas_linhas_mesmo_envio_nao_duplicam_frete(tmp_path):
    p = arquivo_ml(tmp_path)
    rel = ler_envios_conciliacao_ml(p)
    assert rel["envios"]["48673571926"]["frete_vendedor"] == "26.05"
    assert rel["envios"]["48673571926"]["qtd_cobrancas"] == 1
    assert rel["qtd_envios_cobrados"] == 2
    assert rel["total_frete_cobrado"] == "52.10"
    assert "48679999991" not in rel["envios"]


def test_concilia_envio_com_id_sem_presumir_credito(tmp_path):
    p = arquivo_ml(tmp_path)
    dados = previa()
    antes_d100 = dict(dados.transportes_d100[0].d100)
    antes_d190 = dict(dados.transportes_d100[0].d190[0])
    resultado = conciliar_fretes_ml(dados, p)
    assert resultado["qtd_cte"] == 1
    assert resultado["qtd_cte_com_frete_ml_vinculado"] == 1
    assert resultado["ctes"][0]["status"] == "FRETE_CTE_E_ML_CONFEREM_SEM_HOMOLOGACAO"
    assert resultado["nfes_sem_cte"][0]["numero"] == "159"
    assert resultado["nfes_sem_cte"][0]["frete_ml"] == "26.05"
    assert resultado["qtd_cte_id_e_valor_conferem"] == 1
    assert resultado["frete_cte_com_id_e_valor_conferidos"] == "26.05"
    assert resultado["qtd_cte_com_sku_divergente"] == 0
    assert resultado["credito_icms_apropriado"] is None
    assert dados.transportes_d100[0].d100 == antes_d100
    assert dados.transportes_d100[0].d190[0] == antes_d190
    assert "NAO TRANSMITIR" in formatar_painel_fretes_ml(resultado)


def test_nao_inferir_vinculo_apenas_por_sku_data_ou_valor(tmp_path):
    resultado = conciliar_fretes_ml(previa(sem_id=True), arquivo_ml(tmp_path))
    assert resultado["qtd_cte_com_frete_ml_vinculado"] == 0
    assert resultado["ctes"][0]["status"] == "ID_ENVIO_AUSENTE_NO_XML"


def test_envio_compartilhado_nao_homologa(tmp_path):
    dados = previa()
    dados.documentos[1].ids_envio_ml = ["48673571926"]
    dados.documentos[1].codigos_itens_xml = ["CAP-490PT"]
    resultado = conciliar_fretes_ml(dados, arquivo_ml(tmp_path))
    assert resultado["ctes"][0]["status"] == "ENVIO_COMPARTILHADO_REVISAR"
    assert resultado["qtd_cte_com_frete_ml_vinculado"] == 0


def test_sku_divergente_nao_perde_coincidencia_financeira(tmp_path):
    dados = previa()
    dados.documentos[1].codigos_itens_xml = ["CAP-489BC-OUTRO"]
    resultado = conciliar_fretes_ml(dados, arquivo_ml(tmp_path))
    assert resultado["qtd_cte_id_e_valor_conferem"] == 1
    assert resultado["qtd_cte_com_frete_ml_vinculado"] == 0
    assert resultado["qtd_cte_com_sku_divergente"] == 1
    assert resultado["ctes"][0]["id_e_valor_conferem"] is True
    assert resultado["ctes"][0]["status"] == "SKU_DIVERGENTE_REVISAR"
    assert resultado["ctes"][0]["sku_xml"] == ["CAP-489BC-OUTRO"]
    assert resultado["ctes"][0]["sku_ml"] == ["CAP-489BC"]
    assert resultado["credito_icms_apropriado"] is None


def test_id_encontrado_com_frete_zero_nao_e_quitado(tmp_path):
    p = arquivo_ml(tmp_path)
    from openpyxl import load_workbook
    wb = load_workbook(p)
    ws = wb.active
    ws.append(["30/11/2026", "2004", "Venda", "Pago", "30/11/2026",
               "CAP-489BC", "48628010769", -26.05])
    wb.save(p)
    resultado = conciliar_fretes_ml(previa(), p)
    assert resultado["ctes"][0]["status"] == "ENVIO_LOCALIZADO_SEM_COBRANCA_NO_RELATORIO"
    assert resultado["ctes"][0]["id_e_valor_conferem"] is False
    assert resultado["qtd_cte_sem_cobranca_no_relatorio"] == 1
    assert resultado["credito_icms_apropriado"] is None


def test_descricao_ml_e_periodo_faturamento_auxiliam_triagem(tmp_path):
    p = arquivo_ml(tmp_path)
    from openpyxl import load_workbook
    wb = load_workbook(p)
    ws = wb.active
    ws.cell(row=3, column=9).value = "Item"
    ws.cell(row=3, column=10).value = "Período de faturamento"
    ws.cell(row=4, column=9).value = "Capacete tamanho 59/60"
    ws.cell(row=4, column=10).value = "2026-12"
    ws.cell(row=5, column=9).value = "Capacete tamanho 59/60"
    ws.cell(row=5, column=10).value = "2026-12"
    ws.cell(row=6, column=10).value = "2026-12"  # Envio vinculado ao CT-e
    wb.save(p)
    dados = previa()
    dados.documentos[0].descricoes_itens_xml = ["Capacete tamanho 55/56"]
    dados.documentos[1].descricoes_itens_xml = ["Capacete tamanho 57/58"]
    dados.documentos[1].codigos_itens_xml = ["CAP-489BC-OUTRO"]
    resultado = conciliar_fretes_ml(dados, p)
    cte = resultado["ctes"][0]
    assert cte["status"] == "SKU_DIVERGENTE_REVISAR"
    assert cte["descricoes_xml"] == ["Capacete tamanho 57/58"]
    assert cte["periodos_faturamento_ml"] == ["2026-12"]
    texto = formatar_painel_fretes_ml(resultado)
    assert "Descricao NF-e: Capacete tamanho 57/58" in texto


def test_periodo_faturamento_nao_vaza_entre_envios(tmp_path):
    p = arquivo_ml(tmp_path)
    from openpyxl import load_workbook
    wb = load_workbook(p)
    ws = wb.active
    ws.cell(row=3, column=10).value = "Período de faturamento"
    ws.cell(row=4, column=10).value = "2026-12"  # Envio da NF-e 159
    wb.save(p)
    resultado = conciliar_fretes_ml(previa(), p)
    assert resultado["nfes_sem_cte"][0]["periodos_faturamento_ml"] == ["2026-12"]
    assert resultado["ctes"][0]["periodos_faturamento_ml"] == []
    assert resultado["credito_icms_apropriado"] is None


def test_cobertura_full_conta_envios_sem_confundir_com_nfe(tmp_path):
    arquivo = arquivo_ml(tmp_path)
    rel = ler_envios_conciliacao_ml(arquivo)
    from src.sped.gerador_xml_frete_ml import resumir_cobertura_vendas_full
    p = previa()
    resultado = resumir_cobertura_vendas_full(p, rel)
    assert resultado["nfes_saida_xml"] == 2
    assert resultado["envios_pagos_relatorio"] == 2
    assert resultado["envios_com_nfe_vinculada"] == 2
    assert resultado["envios_sem_nfe_vinculada_no_lote"] == 0
    assert resultado["cobertura_fiscal_completa_confirmada"] is False
    assert resultado["apto_transmitir"] is False


def test_cobertura_full_detecta_id_sem_nfe_sem_inventar_documento(tmp_path):
    rel = ler_envios_conciliacao_ml(arquivo_ml(tmp_path))
    from src.sped.gerador_xml_frete_ml import resumir_cobertura_vendas_full
    p = previa(sem_id=True)
    antes = dict(p.transportes_d100[0].d100)
    resultado = resumir_cobertura_vendas_full(p, rel)
    assert resultado["envios_sem_nfe_vinculada_no_lote"] == 1
    assert resultado["nfes_sem_id_envio"] == 1
    assert resultado["ids_envios_sem_nfe_vinculada"] == ["48628010769"]
    assert resultado["cnpj_conta_ml_confirmado"] is False
    assert p.transportes_d100[0].d100 == antes


def test_cobertura_full_identifica_multiplas_nfe_por_envio(tmp_path):
    rel = ler_envios_conciliacao_ml(arquivo_ml(tmp_path))
    from src.sped.gerador_xml_frete_ml import resumir_cobertura_vendas_full
    p = previa()
    p.documentos[1].ids_envio_ml = ["48673571926"]
    resultado = resumir_cobertura_vendas_full(p, rel)
    assert resultado["envios_vinculados_multiplas_nfes"] == 1
    assert resultado["envios_com_nfe_vinculada"] == 1
    assert resultado["envios_sem_nfe_vinculada_no_lote"] == 1


def test_painel_conciliacao_inclui_cobertura_full_nao_homologada(tmp_path):
    resultado = conciliar_fretes_ml(previa(), arquivo_ml(tmp_path))
    painel = formatar_painel_fretes_ml(resultado)
    assert "COBERTURA DAS VENDAS FULL" in painel
    assert "Envios pagos no relatorio: 2" in painel
    assert "Nao usar totais de envio como base de calculo de ICMS" in painel
    assert resultado["credito_icms_apropriado"] is None


def test_conciliacao_agrega_padroes_sku_e_pendencias_financeiras(tmp_path):
    dados = previa()
    dados.documentos[1].codigos_itens_xml = ["CAP-489BC"]
    p = arquivo_ml(tmp_path)
    from openpyxl import load_workbook
    wb = load_workbook(p)
    ws = wb.active
    ws.cell(row=6, column=6).value = "CAP-490BC"
    wb.save(p)
    resultado = conciliar_fretes_ml(dados, p)
    assert resultado["padroes_sku_divergentes"] == [{
        "sku_nfe": "CAP-489BC",
        "sku_ml": "CAP-490BC",
        "qtd_ctes": 1,
    }]
    assert resultado["divergencias_multiplos_skus"] == 0
    assert resultado["ctes_pendentes_financeiros"] == []
    texto = formatar_painel_fretes_ml(resultado)
    assert "PADROES DE DIVERGENCIA DE SKU" in texto
    assert "CAP-489BC (NF-e) x CAP-490BC (ML): 1 CT-e" in texto


def test_conciliacao_lista_cte_sem_envio_financeiro(tmp_path):
    dados = previa()
    dados.documentos[1].ids_envio_ml = ["48888888888"]
    resultado = conciliar_fretes_ml(dados, arquivo_ml(tmp_path))
    assert len(resultado["ctes_pendentes_financeiros"]) == 1
    pendente = resultado["ctes_pendentes_financeiros"][0]
    assert pendente["numero_cte"] == "177224433"
    assert pendente["envio"] == "48888888888"
    assert pendente["status"] == "ENVIO_NAO_LOCALIZADO"
    assert "CT-e 177224433 / NF-e 127" in formatar_painel_fretes_ml(resultado)
