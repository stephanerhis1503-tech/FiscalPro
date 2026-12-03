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
    "cnpj_escritorio", "cep_contador", "endereco_contador",
    "numero_contador", "complemento_contador", "bairro_contador",
    "fone_contador", "fax_contador", "email_contador",
    "codigo_municipio_contador",
)
# Ordem e nomes dos campos 0100 conforme Guia Pratico EFD-ICMS/IPI 3.2.2.
CAMPOS_REGISTRO_0100 = (
    ("NOME", "nome_contador"), ("CPF", "cpf_contador"),
    ("CRC", "crc_contador"), ("CNPJ", "cnpj_escritorio"),
    ("CEP", "cep_contador"), ("END", "endereco_contador"),
    ("NUM", "numero_contador"), ("COMPL", "complemento_contador"),
    ("BAIRRO", "bairro_contador"), ("FONE", "fone_contador"),
    ("FAX", "fax_contador"), ("EMAIL", "email_contador"),
    ("COD_MUN", "codigo_municipio_contador"),
)
UFS_BR = frozenset(
    "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN "
    "RS RO RR SC SP SE TO".split()
)


def _apenas_digitos(valor: str) -> str:
    return re.sub(r"\D", "", valor)


def _cpf_valido(cpf: str) -> bool:
    if len(cpf) != 11 or len(set(cpf)) == 1:
        return False
    for pos in (9, 10):
        soma = sum(int(cpf[i]) * (pos + 1 - i) for i in range(pos))
        digito = (soma * 10) % 11
        if digito == 10:
            digito = 0
        if int(cpf[pos]) != digito:
            return False
    return True


def _cnpj_valido(cnpj: str) -> bool:
    if len(cnpj) != 14 or len(set(cnpj)) == 1:
        return False
    for n, pesos in (
        (12, (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)),
        (13, (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)),
    ):
        resto = sum(int(cnpj[i]) * pesos[i] for i in range(n)) % 11
        digito = 0 if resto < 2 else 11 - resto
        if int(cnpj[n]) != digito:
            return False
    return True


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
        # Guardar numeros como texto, sem pontuacao; manter zeros iniciais do CRC.
        for chave in (
            "cpf_contador", "cnpj_escritorio", "cep_contador",
            "fone_contador", "fax_contador", "codigo_municipio_contador",
        ):
            if self.cadastro_efd.get(chave):
                self.cadastro_efd[chave] = _apenas_digitos(self.cadastro_efd[chave])
        cpf = self.cadastro_efd.get("cpf_contador", "")
        if cpf and not _cpf_valido(cpf):
            raise ValueError("CPF do contabilista possui digitos verificadores invalidos")
        cnpj_contabilidade = self.cadastro_efd.get("cnpj_escritorio", "")
        if cnpj_contabilidade and not _cnpj_valido(cnpj_contabilidade):
            raise ValueError("CNPJ do escritorio possui digitos verificadores invalidos")
        cep_contador = self.cadastro_efd.get("cep_contador", "")
        if cep_contador and not re.fullmatch(r"\d{8}", cep_contador):
            raise ValueError("CEP do contabilista precisa conter 8 digitos")
        cod_mun_contador = self.cadastro_efd.get("codigo_municipio_contador", "")
        if cod_mun_contador and not re.fullmatch(r"\d{7}", cod_mun_contador):
            raise ValueError("Municipio do contabilista precisa conter 7 digitos")
        for campo in ("fone_contador", "fax_contador"):
            telefone = self.cadastro_efd.get(campo, "")
            if telefone and not re.fullmatch(r"\d{10,11}", telefone):
                raise ValueError(f"{campo}: informar DDD e numero, 10 ou 11 digitos")
        limites = {
            "nome_contador": 100, "crc_contador": 15,
            "endereco_contador": 60, "numero_contador": 10,
            "complemento_contador": 60, "bairro_contador": 60,
        }
        for campo, limite in limites.items():
            if len(self.cadastro_efd.get(campo, "")) > limite:
                raise ValueError(f"{campo} excede {limite} caracteres")
        email = self.cadastro_efd.get("email_contador", "")
        if email and (len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email)):
            raise ValueError("Endereco de email do contabilista invalido")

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

    def previa_registro_0100(self) -> dict[str, str]:
        """Visualizacao dos 14 campos 0100, SEM montar linha TXT."""
        return {
            "REG": "0100",
            **{
                nome_campo: self.cadastro_efd.get(chave_cadastro, "")
                for nome_campo, chave_cadastro in CAMPOS_REGISTRO_0100
            },
        }

    def como_dict(self) -> dict[str, object]:
        return {
            "tipo": "CADASTRO_EFD_PRELIMINAR",
            "cnpj_empresa": self.cnpj_empresa,
            "competencia": self.competencia,
            "uf": self.uf,
            "fonte": self.fonte,
            "cadastro_efd": dict(self.cadastro_efd),
            "dados_complementares": dict(self.dados_complementares),
            "registro_0100_previa": self.previa_registro_0100(),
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
