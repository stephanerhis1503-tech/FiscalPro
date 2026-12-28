"""O trabalho D190/E110 deve sobreviver a reinicializacao do gerador."""
from pathlib import Path
import json

import pytest

from src.sped.gerador_xml_autosessao import (
    caminho_progresso, salvar_progresso, recuperar_progresso, ultimo_progresso,
)


CNPJ = "68119724000273"


def _dados():
    return {
        "cnpj": CNPJ, "competencia": "11/2026", "uf": "SP",
        "cadastro_preliminar": {},
        "confirmacoes_apuracao": {
            "cnpj_empresa": CNPJ,
            "competencia": "11/2026",
            "origem": "DECLARADO_PELO_USUARIO",
            "campos_e110_documentados": {
                "VL_TOT_DEBITOS": {
                    "valor": "188.50", "referencia": "Livro fiscal e C190 conferidos",
                },
                "VL_TOT_CREDITOS": {
                    "valor": "26.86", "referencia": "CT-e e direito ao credito conferidos",
                },
            },
            "revisao_transferencia_credito": {
                "confirmado": True,
                "referencia": "EFD anterior e saldos conferidos",
            },
            "conciliacao_documental": {
                "confirmado": True,
                "referencia": "XMLs e eventos conciliados",
            },
            "cod_fin_efd": "0",
            "origem_cod_fin_efd": "DECLARADO_PELO_USUARIO",
            "efd_anterior_recepcionada": False,
        },
        "correcoes_cde_documentadas": {
            "cnpj_empresa": CNPJ, "competencia": "11/2026",
            "origem": "DECLARADO_PELO_USUARIO",
            "itens": [{
                "registro": "D190", "chave": "1"*44,
                "indice": 0, "campo": "CST_ICMS",
                "valor_corrigido": "000",
                "referencia_documental": "CT-e e TXT PVA revisados",
                "justificativa": "CST de origem conferido",
                "documentacao_validada": True,
                "valor_original": "REVISAR_ORIGEM",
                "contexto": {
                    "CST_ICMS": "REVISAR_ORIGEM",
                    "CFOP": "2353", "ALIQ_ICMS": "12.00",
                },
            }],
        },
    }


def test_checkpoint_e110_e_d190_recuperados_sem_reentrada(tmp_path: Path):
    xmls = tmp_path / "fonte.xml"
    xmls.write_text("<fonte />", encoding="utf-8")
    base = tmp_path / "backup"
    salvo = salvar_progresso(_dados(), [str(xmls)], base=base)
    assert salvo == caminho_progresso(CNPJ, "11/2026", "SP", base=base)
    assert ultimo_progresso(base=base) == salvo
    estado, fontes = recuperar_progresso(salvo)
    assert fontes == [str(xmls.resolve())]
    assert estado.confirmacoes.campos_e110_documentados["VL_TOT_CREDITOS"]["valor"] == "26.86"
    assert len(estado.correcoes_cde_documentadas["itens"]) == 1
    assert estado.confirmacoes.cod_fin_efd == "0"


def test_checkpoint_bloqueia_xml_modificado_sem_apagar_backup(tmp_path: Path):
    xmls = tmp_path / "fonte.xml"
    xmls.write_text("<fonte />", encoding="utf-8")
    salvo = salvar_progresso(_dados(), [str(xmls)], base=tmp_path / "backup")
    antes = salvo.read_bytes()
    xmls.write_text("<fonte alterada='sim' />", encoding="utf-8")
    with pytest.raises(ValueError, match="alterados"):
        recuperar_progresso(salvo)
    assert salvo.read_bytes() == antes


def test_checkpoint_falha_nao_sobrescreve_sessao_valida(tmp_path: Path):
    xmls = tmp_path / "fonte.xml"
    xmls.write_text("<fonte />", encoding="utf-8")
    base = tmp_path / "backup"
    valido = salvar_progresso(_dados(), [str(xmls)], base=base)
    antes = valido.read_bytes()
    errado = _dados()
    errado["confirmacoes_apuracao"]["campos_e110_documentados"]["VL_TOT_DEBITOS"] = {
        "valor": "188.50", "referencia": "",
    }
    with pytest.raises(ValueError):
        salvar_progresso(errado, [str(xmls)], base=base)
    assert valido.read_bytes() == antes
    assert not list(base.glob(".tmp_sped_*"))


def test_checkpoint_guarda_referencias_sem_copiar_xml(tmp_path: Path):
    xmls = tmp_path / "fonte.xml"
    xmls.write_text("<documento>contem-dados-xml-nao-copiar</documento>", encoding="utf-8")
    salvo = salvar_progresso(_dados(), [str(xmls)], base=tmp_path / "backup")
    data = json.loads(salvo.read_text(encoding="utf-8"))
    assert data["tipo"] == "SESSAO_GERADOR_SPED_XML"
    assert "contem-dados-xml-nao-copiar" not in salvo.read_text(encoding="utf-8")
    assert len(data["impressao_fontes"]) == 1
    assert "documentos" not in data


def test_checkpoint_copia_numerada_restaurada_sem_perder_correcoes(tmp_path: Path):
    xml = tmp_path / "fonte.xml"
    xml.write_text("<fonte />", encoding="utf-8")
    original = salvar_progresso(_dados(), [str(xml)], base=tmp_path / "backup")
    copia = original.with_name(original.stem + "(1).json")
    copia.write_bytes(original.read_bytes())
    estado, fontes = recuperar_progresso(copia)
    assert estado.cnpj == CNPJ
    assert len(estado.correcoes_cde_documentadas["itens"]) == 1
    assert fontes == [str(xml.resolve())]


def test_checkpoint_copia_numerada_nao_ignora_xml_alterado(tmp_path: Path):
    xml = tmp_path / "fonte.xml"
    xml.write_text("<fonte />", encoding="utf-8")
    original = salvar_progresso(_dados(), [str(xml)], base=tmp_path / "backup")
    copia = original.with_name(original.stem + "(2).json")
    copia.write_bytes(original.read_bytes())
    xml.write_text("<fonte alterada='sim' />", encoding="utf-8")
    with pytest.raises(ValueError, match="alterados"):
        recuperar_progresso(copia)
