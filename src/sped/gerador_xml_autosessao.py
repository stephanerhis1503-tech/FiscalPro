"""Backup local e retomada de declaracoes do Gerador SPED XML.

Grava apenas informacoes declaradas, referencias e caminhos das fontes;
nunca copia os XMLs nem transforma referencias em EFD validada.
"""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Any, Mapping

from src.sped.gerador_xml_cadastro import UFS_BR
from src.sped.gerador_xml_sessao import carregar_estado_teste


def pasta_progresso(base: str | Path | None = None) -> Path:
    if base is not None:
        return Path(base)
    raiz = os.getenv("LOCALAPPDATA")
    if raiz:
        return Path(raiz) / "FiscalPro" / "GeradorSPED"
    return Path.home() / ".local" / "share" / "FiscalPro" / "GeradorSPED"


def caminho_progresso(
    cnpj: str, competencia: str, uf: str, *,
    base: str | Path | None = None,
) -> Path:
    if not re.fullmatch(r"\d{14}", cnpj):
        raise ValueError("CNPJ invalido para salvar a sessao")
    if not re.fullmatch(r"(0[1-9]|1[0-2])/20\d{2}", competencia):
        raise ValueError("Competencia invalida para salvar a sessao")
    if uf not in UFS_BR:
        raise ValueError("UF invalida para salvar a sessao")
    return pasta_progresso(base) / (
        f"sessao_{cnpj}_{competencia.replace('/', '-')}_{uf}.json"
    )


def _hash_arquivo(caminho: Path, digest: Any) -> None:
    with caminho.open("rb") as stream:
        while pedaco := stream.read(256 * 1024):
            digest.update(pedaco)


def impressao_fontes(fontes: list[str]) -> dict[str, str]:
    """Resumo criptografico das fontes, sem incluir XML/ZIP no JSON."""
    hashes: dict[str, str] = {}
    for nome in fontes:
        caminho = Path(nome)
        if not caminho.exists():
            raise ValueError(f"Fonte nao encontrada: {nome}")
        digest = sha256()
        if caminho.is_file():
            if caminho.suffix.lower() not in (".xml", ".zip"):
                raise ValueError(f"Fonte com extensao inesperada: {nome}")
            digest.update(b"arquivo\x00")
            _hash_arquivo(caminho, digest)
        elif caminho.is_dir():
            digest.update(b"pasta\x00")
            arquivos = sorted(
                (p for p in caminho.rglob("*")
                 if p.is_file() and p.suffix.lower() in (".xml", ".zip")),
                key=lambda p: p.relative_to(caminho).as_posix(),
            )
            if not arquivos:
                raise ValueError(f"Pasta sem XMLs/ZIPs: {nome}")
            for arquivo in arquivos:
                digest.update(
                    arquivo.relative_to(caminho).as_posix().encode("utf-8")
                )
                digest.update(b"\x00")
                _hash_arquivo(arquivo, digest)
        else:
            raise ValueError(f"Fonte nao e arquivo ou pasta: {nome}")
        hashes[str(caminho.resolve())] = digest.hexdigest()
    return hashes


def salvar_progresso(
    declaracoes: Mapping[str, object], fontes: list[str], *,
    base: str | Path | None = None,
) -> Path:
    """Valida sessao e grava JSON de modo atomico, sem substituir em falha."""
    cnpj = str(declaracoes.get("cnpj") or "")
    competencia = str(declaracoes.get("competencia") or "")
    uf = str(declaracoes.get("uf") or "")
    destino = caminho_progresso(cnpj, competencia, uf, base=base)
    if not isinstance(fontes, list) or not fontes or not all(
        isinstance(x, str) and x for x in fontes
    ):
        raise ValueError("Nao ha fontes XML/ZIP para guardar o progresso")
    origem = {str(Path(nome).resolve()) for nome in fontes}
    if len(origem) != len(fontes):
        raise ValueError("Fontes repetidas na sessao")
    copia: dict[str, object] = {
        **declaracoes,
        "tipo": "SESSAO_GERADOR_SPED_XML",
        "fontes": sorted(origem),
        "impressao_fontes": impressao_fontes(sorted(origem)),
        "versao_progresso": 1,
    }
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=destino.parent, prefix=".tmp_sped_",
            suffix=".json", delete=False,
        ) as arquivo:
            temporario = Path(arquivo.name)
            os.chmod(temporario, 0o600)
            json.dump(copia, arquivo, indent=2, ensure_ascii=False)
            arquivo.flush()
            os.fsync(arquivo.fileno())
        # Evitar gravar checkpoint que o leitor nao conseguiria retomar.
        carregar_estado_teste(temporario)
        temporario.replace(destino)
    finally:
        if temporario is not None and temporario.exists():
            temporario.unlink()
    return destino


def ultimo_progresso(*, base: str | Path | None = None) -> Path | None:
    pasta = pasta_progresso(base)
    if not pasta.is_dir():
        return None
    candidatos = [p for p in pasta.glob("sessao_*.json") if p.is_file()]
    return max(candidatos, key=lambda p: p.stat().st_mtime_ns) if candidatos else None


def recuperar_progresso(
    arquivo: str | Path,
) -> tuple[object, list[str]]:
    """Somente reabre as fontes se IDENTICAS ao backup validado."""
    caminho = Path(arquivo)
    if caminho.stat().st_size > 12 * 1024 * 1024:
        raise ValueError("Checkpoint excede o limite de 12 MB")
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    if not isinstance(dados, dict) or dados.get("tipo") != "SESSAO_GERADOR_SPED_XML":
        raise ValueError("Arquivo nao e checkpoint de progresso do gerador")
    estado = carregar_estado_teste(caminho)
    fontes = dados.get("fontes")
    guardados = dados.get("impressao_fontes")
    if (
        not isinstance(fontes, list) or not fontes
        or not all(isinstance(f, str) and f for f in fontes)
        or not isinstance(guardados, dict) or set(guardados) != set(fontes)
    ):
        raise ValueError("Checkpoint sem fontes XML/ZIP identificadas")
    hashes = impressao_fontes(fontes)
    if hashes != guardados:
        raise ValueError(
            "Os XMLs/ZIPs foram alterados desde o salvamento. "
            "Os dados permanecem guardados, mas nao serao aplicados "
            "automaticamente a fontes diferentes."
        )
    nome_esperado = caminho_progresso(
        estado.cnpj, estado.competencia, estado.uf, base=caminho.parent
    ).name
    # O Windows acrescenta "(1)", "(2)" ao baixar/copiar um backup.
    # A identidade real ja foi validada no conteudo e nos hashes das fontes.
    nome_base = Path(nome_esperado).stem
    if not re.fullmatch(rf"{re.escape(nome_base)}(?:\\(\\d+\\))?\\.json", caminho.name):
        raise ValueError("Checkpoint com nome de outro estabelecimento/periodo")
    return estado, fontes
