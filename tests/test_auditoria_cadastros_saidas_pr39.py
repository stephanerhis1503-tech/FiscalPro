"""PR39: auditoria operacional somente de XML de SAIDAS proprias.

Sem escrita em SPED, XML, banco ou regras, inclusive ao exportar Excel.
"""
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from src.services.auditoria_cadastros_saidas_service import (
    AuditoriaCadastrosSaidasService as Auditor,
    _mes,
)


CNPJ = "11809691000195"
FORNECEDOR = "34790420000130"


@dataclass
class Item:
    numero_item: str = "1"
    codigo: str = "SKU-1"
    descricao: str = "CHAVE DE LUZ TITAN150"
    ncm: str = "85365090"
    cest: str = "0106500"
    cfop: str = "5102"
    cst_icms: str = "00"
    cst_pis: str = "01"
    cst_cofins: str = "01"
    aliquota_pis: float = 1.65
    aliquota_cofins: float = 7.60
    tem_icms_uf_dest: bool = False


@dataclass
class Doc:
    chave: str
    emitente_cnpj: str
    numero: str = "100"
    modelo: str = "55"
    data_emissao: str = "2026-11-05"
    tipo_operacao: str = "1"
    uf_emitente: str = "MG"
    uf_destinatario: str = "MG"
    destinatario_contribuinte: bool = True
    consumidor_final: bool = False
    protocolo_status: str = "100"
    itens: list[Item] = field(default_factory=lambda: [Item()])


@dataclass
class Lote:
    documentos: dict = field(default_factory=dict)
    documentos_nfce: dict = field(default_factory=dict)


def _rodar(lote, linhas=None, regras=None, regime="LUCRO REAL", competencia="11/2026"):
    return Auditor.auditar(
        linhas or [], lote, cnpj=CNPJ, empresa="Mega Motos Trilha",
        regime=regime, competencia=competencia,
        regras_por_ncm={} if regras is None else regras,
    )


def test_interpretar_mes_sped_sem_confundir_dia():
    assert _mes("01/11/2026 até 30/11/2026") == "2026-11"
    assert _mes("2026-11") == "2026-11"
    assert _mes("11/2026") == "2026-11"


def test_ignorar_xml_de_fornecedor_e_fora_da_competencia():
    propria = Doc(chave="1" * 44, emitente_cnpj=CNPJ)
    fornecedor = Doc(chave="2" * 44, emitente_cnpj=FORNECEDOR)
    dezembro = Doc(chave="3" * 44, emitente_cnpj=CNPJ, data_emissao="2026-12-22")
    lote = Lote(documentos={x.chave: x for x in [propria, fornecedor, dezembro]})
    r = _rodar(lote)
    assert r.documentos == 1
    assert r.documentos_ignorados_outros_emitentes == 1
    assert r.itens == 1
    assert all(x.chave == propria.chave for x in r.linhas)


def test_bloqueia_apenas_notas_de_fornecedores():
    lote = Lote(documentos={"f": Doc(chave="f" * 44, emitente_cnpj=FORNECEDOR)})
    with pytest.raises(ValueError, match="emitidas pelo CNPJ"):
        _rodar(lote)


def test_cadastro_sped_divergente_do_xml_gera_revisao():
    cadastro = "|0200|SKU-1|CHAVE LUZ|7890000000000||UN|00|87141000|||||0199900|\n"
    lote = Lote(documentos={"1": Doc(chave="1" * 44, emitente_cnpj=CNPJ)})
    r = _rodar(lote, linhas=[cadastro])
    campos = {x.campo for x in r.achados}
    assert "NCM cadastro x saida" in campos
    assert "CEST cadastro x saida" in campos
    assert not any(x.nivel == "ERRO" and x.categoria == "CADASTRO" for x in r.achados)


def test_nao_chama_zero_cobertura_de_conformidade():
    lote = Lote(documentos={"1": Doc(chave="1" * 44, emitente_cnpj=CNPJ)})
    r = _rodar(lote)
    assert r.itens_sem_regra == 1
    assert r.itens_com_regra == 0
    assert r.linhas[0].status != "OK"
    assert "Sem regra" in " ".join(r.observacoes) or "sem regra" in " ".join(r.observacoes)


def test_cfop_saida_incompativel_e_detectado():
    d = Doc(chave="1" * 44, emitente_cnpj=CNPJ, itens=[Item(cfop="1102")])
    r = _rodar(Lote(documentos={d.chave: d}))
    assert any(x.nivel == "ERRO" and x.campo == "CFOP" for x in r.achados)


def test_pis_cofins_nao_recebe_cst04_por_ex_tipi_indevido():
    d = Doc(chave="1" * 44, emitente_cnpj=CNPJ, itens=[
        Item(cst_pis="04", cst_cofins="04"),
    ])
    r = _rodar(Lote(documentos={d.chave: d}))
    assert any(x.campo == "CST PIS/COFINS" and x.nivel == "REVISAR" for x in r.achados)


def test_xml_nfe_e_nfce_do_proprio_cnpj():
    d = Doc(chave="1" * 44, emitente_cnpj=CNPJ)
    cupom = Doc(chave="2" * 44, emitente_cnpj=CNPJ, modelo="65", numero="111")
    r = _rodar(Lote(documentos={d.chave: d}, documentos_nfce={cupom.chave: cupom}))
    assert r.documentos == 1 and r.documentos_nfce == 1


def test_exportacao_excel_nao_executa_alteracao(tmp_path):
    d = Doc(chave="1" * 44, emitente_cnpj=CNPJ)
    r = _rodar(Lote(documentos={d.chave: d}))
    destino = r.exportar_excel(tmp_path / "audit.xlsx")
    assert destino.exists()
    from openpyxl import load_workbook
    wb = load_workbook(destino, read_only=True)
    assert wb.sheetnames == ["Resumo", "Saidas proprias", "Revisar e corrigir"]
    assert wb["Resumo"]["B8"].value == 1


def test_regime_desconhecido_bloqueia_apuracao():
    lote = Lote(documentos={"1": Doc(chave="1" * 44, emitente_cnpj=CNPJ)})
    with pytest.raises(ValueError, match="regime tributario"):
        _rodar(lote, regime="OUTRO")
