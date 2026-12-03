"""Cadastro preliminar da EFD ICMS/IPI a partir de dados documentados.

Nao gera registro 0000 ou 0100 em TXT. Mantem campos desconhecidos vazios e
exige separacao por CNPJ/competencia para evitar mesclar estabelecimentos.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping
import json
import re

CAMPOS_CADASTRAIS = (
    "razao_social", "ie", "codigo_municipio", "perfil_efd", "ind_ativ",
    "nome_contador", "cpf_contador", "crc_contador",
)
UFS_BR = frozenset(
    "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN "
    "RS RO RR SC SP SE TO".split()
)


@dataclass
class CadastroEFDPreliminar:
    """Dados informados nos comprovantes, nao homologados no PVA."""

    cnpj_empresa: str
    competencia: str
    uf: str
    cadastro_efd: dict[str, str] = field(default_factory=dict)
    dados_complementares: dict[str, str] = field(default_factory=dict)
    fonte: str = "INFORMADO_PELO_USUARIO"

    def __post_init__(self) -> None:
        self.cnpj_empresa = re.sub(r"\D", "", self.cnpj_empresa)
        self.uf = self.uf.strip().upper()
        self.competencia = self.competencia.strip()
        if not re.fullmatch(r"\d{14}", self.cnpj_empresa):
            raise ValueError("CNPJ do estabelecimento precisa de 14 digitos")
        if self.uf not in UFS_BR:
            raise ValueError("UF do estabelecimento invalida")
        if not re.fullmatch(r"(0[1-9]|1[0-2])/\d{4}", self.competencia):
            raise ValueError("Competencia deve estar no formato MM/AAAA")
        if not isinstance(self.cadastro_efd, dict) or not isinstance(self.dados_complementares, dict):
            raise ValueError("Cadastro EFD e dados complementares devem ser objetos")
        if any(k not in CAMPOS_CADASTRAIS for k in self.cadastro_efd):
            raise ValueError("Cadastro EFD contem campos desconhecidos")
        self.cadastro_efd = {
            k: str(v).strip() for k, v in self.cadastro_efd.items()
            if v is not None
        }
        self.dados_complementares = {
            str(k): str(v).strip() for k, v in self.dados_complementares.items()
            if v is not None
        }
        ie = self.cadastro_efd.get("ie", "")
        if ie and self.uf == "SP" and not re.fullmatch(r"\d{12}", ie):
            raise ValueError("Inscricao estadual de SP deve conter 12 digitos")
        municipio = self.cadastro_efd.get("codigo_municipio", "")
        if municipio and not re.fullmatch(r"\d{7}", municipio):
            raise ValueError("Codigo IBGE municipal precisa de sete digitos")
        if municipio and self.uf == "SP" and not municipio.startswith("35"):
            raise ValueError("Municipio informado nao pertence a UF SP")
        perfil = self.cadastro_efd.get("perfil_efd", "")
        if perfil and perfil not in {"A", "B", "C"}:
            raise ValueError("Perfil EFD deve ser A, B ou C")
        atividade = self.cadastro_efd.get("ind_ativ", "")
        if atividade and atividade not in {"0", "1"}:
            raise ValueError("IND_ATIV deve ser 0 ou 1")
        cpf = self.cadastro_efd.get("cpf_contador", "")
        if cpf and not re.fullmatch(r"\d{11}", re.sub(r"\D", "", cpf)):
            raise ValueError("CPF do contador precisa de 11 digitos")

    @classmethod
    def de_dict(cls, payload: Mapping[str, object]) -> "CadastroEFDPreliminar":
        if payload.get("tipo") != "CADASTRO_EFD_PRELIMINAR":
            raise ValueError("Arquivo nao e cadastro preliminar do gerador de SPED")
        campos = payload.get("cadastro_efd")
        extras = payload.get("dados_complementares", {})
        if not isinstance(campos, dict) or not isinstance(extras, dict):
            raise ValueError("Cadastro EFD invalido no arquivo")
        return cls(
            cnpj_empresa=str(payload.get("cnpj_empresa", "")),
            competencia=str(payload.get("competencia", "")),
            uf=str(payload.get("uf", "")),
            cadastro_efd=dict(campos),
            dados_complementares=dict(extras),
            fonte=str(payload.get("fonte", "INFORMADO_PELO_USUARIO")),
        )

    @classmethod
    def carregar_json(cls, arquivo: str | Path) -> "CadastroEFDPreliminar":
        dados = json.loads(Path(arquivo).read_text(encoding="utf-8"))
        if not isinstance(dados, dict):
            raise ValueError("JSON de cadastro deve ser um objeto")
        return cls.de_dict(dados)

    def como_dict(self) -> dict[str, object]:
        return {
            "tipo": "CADASTRO_EFD_PRELIMINAR",
            "cnpj_empresa": self.cnpj_empresa,
            "competencia": self.competencia,
            "uf": self.uf,
            "fonte": self.fonte,
            "cadastro_efd": dict(self.cadastro_efd),
            "dados_complementares": dict(self.dados_complementares),
            "status": "PENDENTE_VALIDACAO_EFD_PVA",
        }

    def salvar_json(self, arquivo: str | Path) -> Path:
        destino = Path(arquivo)
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(
            json.dumps(self.como_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return destino
