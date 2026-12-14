"""Armazenamento no Vercel Blob, com o SDK trocado por um dublê em memória."""

import sys
import types

import pytest

from app.services import armazenamento as modulo


class NaoEncontrado(Exception):
    pass


@pytest.fixture
def blob_falso(monkeypatch):
    guardados: dict[str, bytes] = {}
    sync = types.SimpleNamespace(
        put_blob=lambda caminho, conteudo, **_: guardados.__setitem__(caminho, conteudo),
        get_blob=lambda caminho, **_: types.SimpleNamespace(body=guardados[caminho])
        if caminho in guardados else (_ for _ in ()).throw(NaoEncontrado()),
        delete_blob=lambda caminho, **_: guardados.pop(caminho, None),
    )
    pacote = types.ModuleType("vercel.blob")
    pacote.sync = sync
    pacote.BlobNotFoundError = NaoEncontrado
    monkeypatch.setitem(sys.modules, "vercel.blob", pacote)
    return guardados


def test_salva_le_e_exclui_no_blob(blob_falso):
    loja = modulo.ArmazenamentoFotosBlob()
    loja.salvar("abc.jpg", b"dados")
    assert blob_falso == {"fotos/abc.jpg": b"dados"}
    assert loja.ler("abc.jpg") == b"dados"
    loja.excluir("abc.jpg")
    assert loja.ler("abc.jpg") is None


@pytest.mark.parametrize("nome", ["../x.jpg", "a/b.jpg", "a\\b.jpg", ""])
def test_blob_recusa_nome_com_caminho(blob_falso, nome):
    with pytest.raises(ValueError):
        modulo.ArmazenamentoFotosBlob().salvar(nome, b"x")


def test_fabrica_escolhe_pelo_token(blob_falso, tmp_path):
    config = types.SimpleNamespace(blob_read_write_token=None, upload_dir=str(tmp_path))
    assert isinstance(modulo.criar_armazenamento(config), modulo.ArmazenamentoFotosDisco)
    config.blob_read_write_token = "token"
    assert isinstance(modulo.criar_armazenamento(config), modulo.ArmazenamentoFotosBlob)
