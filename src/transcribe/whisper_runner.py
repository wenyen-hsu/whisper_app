"""Local whisper.cpp transcription.

Transcription runs the Metal ``whisper-cli`` binary. Audio never leaves the machine.
"""
from typing import Optional
import os
import subprocess
import logging
import tempfile

MODEL_PATH = os.getenv("WHISPER_MODEL_PATH", "medium")
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_MIN_MODEL_BYTES = 1_000_000


def _is_real_model(path: str) -> bool:
    """Return whether ``path`` is a ggml weight file rather than a Git LFS pointer.

    Args:
        path: Candidate model path.

    Returns:
        True when the file exists, is large enough to be a model, and does not
        start with a Git LFS pointer header.
    """
    if not path or not os.path.isfile(path):
        return False
    if os.path.getsize(path) < _MIN_MODEL_BYTES:
        return False
    with open(path, "rb") as handle:
        head = handle.read(64)
    return not head.startswith(b"version https://git-lfs")


def resolve_model_path(model_path: str) -> str:
    """Resolve a model name or path to a local ggml file.

    Args:
        model_path: Absolute path, relative path, or a short name such as
            ``medium``.

    Returns:
        Absolute path of the first real model file. When none exists, returns
        the expected path under ``~/.local/share/whispercpp`` so the error
        names the file the CLI needs.
    """
    if _is_real_model(model_path):
        return os.path.abspath(model_path)
    name = "medium"
    if model_path and model_path != "medium":
        base = os.path.basename(model_path)
        if base.startswith("ggml-") and base.endswith(".bin"):
            name = base[len("ggml-") : -len(".bin")]
        elif not model_path.endswith(".bin"):
            name = model_path
    candidates = [
        os.path.join(REPO_ROOT, "models", f"ggml-{name}.bin"),
        os.path.join(
            os.path.expanduser("~"),
            ".local",
            "share",
            "whispercpp",
            f"ggml-{name}.bin",
        ),
    ]
    for candidate in candidates:
        if _is_real_model(candidate):
            return candidate
    return candidates[-1]


def resolve_whisper_cli() -> str:
    """Return the whisper.cpp CLI built for this checkout.

    ``WHISPER_CLI`` wins when it points at an executable. Otherwise the build
    directory under the repo is checked.

    Returns:
        Path to ``whisper-cli`` or the legacy ``main`` binary. The default
        path is returned even when the file is missing so the later error
        includes it.
    """
    env_cli = os.getenv("WHISPER_CLI", "")
    if env_cli and os.path.isfile(env_cli) and os.access(env_cli, os.X_OK):
        return env_cli
    bin_dir = os.path.join(REPO_ROOT, "whisper.cpp", "build", "bin")
    for name in ("whisper-cli", "main"):
        candidate = os.path.join(bin_dir, name)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return os.path.join(bin_dir, "whisper-cli")


class WhisperTranscriber:
    """Transcribe audio with the local whisper.cpp CLI."""

    def __init__(self, model_path: str = MODEL_PATH):
        """Store the requested model. The file is resolved at transcribe time.

        Args:
            model_path: Model name or path. Defaults to ``WHISPER_MODEL_PATH``
                or ``medium``.
        """
        self.model_path = model_path

    def preprocess_audio(self, input_path: str, output_path: str) -> str:
        """Convert audio to 16kHz mono wav for whisper.cpp.

        Args:
            input_path: Source audio file.
            output_path: Destination wav path.

        Returns:
            ``output_path`` after a successful convert.

        Raises:
            RuntimeError: ffmpeg failed. The message includes ffmpeg stderr.
        """
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            input_path,
            "-ar",
            "16000",
            "-ac",
            "1",
            "-f",
            "wav",
            output_path,
        ]
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if proc.returncode != 0:
            err_msg = proc.stderr.decode(errors="ignore")
            raise RuntimeError(f"ffmpeg error: {err_msg}")
        return output_path

    def _segments_to_srt(self, segments):
        """Format segment dicts as SRT text.

        Args:
            segments: Dicts with ``start``, ``end``, and ``text`` keys.

        Returns:
            SRT document text.
        """

        def format_time(seconds):
            ms = int((seconds - int(seconds)) * 1000)
            h = int(seconds // 3600)
            m = int((seconds % 3600) // 60)
            s = int(seconds % 60)
            return f"{h:02}:{m:02}:{s:02},{ms:03}"

        text = ""
        for idx, seg in enumerate(segments, 1):
            start = format_time(seg.get("start", 0))
            end = format_time(seg.get("end", 0))
            seg_text = seg.get("text", "")
            text += f"{idx}\n{start} --> {end}\n{seg_text}\n\n"
        return text

    def transcribe(self, audio_path: str, lang: Optional[str] = None):
        """Transcribe ``audio_path`` with whisper.cpp.

        Non-English language values still pass ``--translate``, matching the
        previous CLI behavior. When ``lang`` is omitted, Google language
        detection is attempted and a non-English result also adds
        ``--translate``. Detection failure is logged and transcription
        continues without that flag.

        Args:
            audio_path: Audio file ffmpeg can read.
            lang: Optional whisper language code.

        Returns:
            Dict with ``text``, ``srt``, and ``segments``.

        Raises:
            RuntimeError: ffmpeg or whisper.cpp failed.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            converted_path = os.path.join(tmpdir, "converted.wav")
            ffmpeg_cmd = [
                "ffmpeg",
                "-y",
                "-i",
                audio_path,
                "-ar",
                "16000",
                "-ac",
                "1",
                "-c:a",
                "pcm_s16le",
                converted_path,
            ]
            try:
                subprocess.run(
                    ffmpeg_cmd,
                    check=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )
            except Exception as e:
                logging.error("[WhisperTranscriber] ffmpeg 轉檔失敗: %s", e)
                raise RuntimeError(f"ffmpeg 轉檔失敗: {e}") from e

            output_base = os.path.join(tmpdir, "result")
            model_path = resolve_model_path(self.model_path)
            detected_lang = None
            try:
                import speech_recognition as sr

                recognizer = sr.Recognizer()
                with sr.AudioFile(converted_path) as source:
                    audio = recognizer.record(source)
                detected_lang = recognizer.recognize_google(audio, show_all=True)
            except Exception as e:
                logging.warning("[WhisperTranscriber] 語音語言偵測失敗: %s", e)
            cli = resolve_whisper_cli()
            cmd = [
                cli,
                converted_path,
                "--model",
                model_path,
                "--output-txt",
                "--output-srt",
                "--output-file",
                output_base,
            ]
            if lang:
                cmd += ["--language", lang]
                if lang != "en":
                    cmd += ["--translate"]
            else:
                if detected_lang and not (
                    isinstance(detected_lang, str) and detected_lang.startswith("en")
                ):
                    cmd += ["--translate"]
            logging.info("[WhisperTranscriber] CLI 參數: %s", " ".join(cmd))
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if proc.returncode != 0:
                err = proc.stderr.decode(errors="ignore")
                logging.error("[WhisperTranscriber] whisper.cpp CLI 執行失敗: %s", err)
                raise RuntimeError(f"whisper.cpp CLI 執行失敗: {err}")
            txt_path = output_base + ".txt"
            srt_path = output_base + ".srt"
            text = ""
            srt = ""
            if os.path.exists(txt_path):
                with open(txt_path, "r", encoding="utf-8") as handle:
                    text = handle.read()
            if os.path.exists(srt_path):
                with open(srt_path, "r", encoding="utf-8") as handle:
                    srt = handle.read()
            return {
                "text": text,
                "srt": srt,
                "segments": [],
            }
