"""Path resolution used by the local whisper.cpp runner."""
import os

from src.transcribe.whisper_runner import (
    _is_real_model,
    build_whisper_command,
    resolve_model_path,
    resolve_whisper_cli,
)


def test_lfs_pointer_is_not_a_model(tmp_path):
    pointer = tmp_path / "ggml-medium.bin"
    pointer.write_text("version https://git-lfs.github.com/spec/v1\noid sha256:abc\n")
    assert _is_real_model(str(pointer)) is False


def test_small_file_is_not_a_model(tmp_path):
    tiny = tmp_path / "ggml-medium.bin"
    tiny.write_bytes(b"\x00" * 100)
    assert _is_real_model(str(tiny)) is False


def test_real_model_file(tmp_path):
    model = tmp_path / "ggml-medium.bin"
    model.write_bytes(b"\x00" * 1_000_000)
    assert _is_real_model(str(model)) is True


def test_resolve_model_path_prefers_real_file(tmp_path):
    model = tmp_path / "custom.bin"
    model.write_bytes(b"\x00" * 1_000_000)
    assert resolve_model_path(str(model)) == str(model)


def test_resolve_whisper_cli_uses_env(tmp_path, monkeypatch):
    cli = tmp_path / "whisper-cli"
    cli.write_text("#!/bin/sh\n")
    cli.chmod(0o755)
    monkeypatch.setenv("WHISPER_CLI", str(cli))
    assert resolve_whisper_cli() == str(cli)


def test_web_upload_uses_local_auto_detect():
    command = build_whisper_command("whisper-cli", "in.wav", "model.bin", "out")
    assert "--language" in command
    assert command[command.index("--language") + 1] == "auto"
    assert "--translate" not in command


def test_explicit_language_is_not_translated():
    command = build_whisper_command(
        "whisper-cli", "in.wav", "model.bin", "out", lang="zh"
    )
    assert command[command.index("--language") + 1] == "zh"
    assert "--translate" not in command


def test_missing_env_cli_falls_back(monkeypatch):
    monkeypatch.delenv("WHISPER_CLI", raising=False)
    resolved = resolve_whisper_cli()
    assert resolved.endswith(os.path.join("whisper.cpp", "build", "bin", "whisper-cli")) or os.access(
        resolved, os.X_OK
    )
