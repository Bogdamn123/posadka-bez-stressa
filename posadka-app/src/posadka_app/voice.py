"""Локальная озвучка отдельным процессом Piper."""
from __future__ import annotations

import base64
import hashlib
import platform
import subprocess
import sys
import threading
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from .storage import data_dir

MODEL = "ru_RU-denis-medium.onnx"
MODEL_URL = (
    "https://huggingface.co/rhasspy/piper-voices/resolve/"
    "e9c8a39444359388adaa94255becb37a5a2b8e51/ru/ru_RU/denis/medium"
)
MODEL_FILES = {
    MODEL: "879bc365cb14d1380e3f5ed6044162ccf54c99f6161871569b7f830aec3ce841",
    f"{MODEL}.json": "5891b94580ae739a8cdc5d17591db6800333f85164d13599aca893883d99b9eb",
    "MODEL_CARD": "917110d5056810771fd3daea2644bbadf1341816b7631f2043b33be245903432",
}
PYTHON_ZIP = "https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-amd64.zip"
PYTHON_SHA256 = "9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38"
WHEEL_ROOT = "https://files.pythonhosted.org/packages"
# Колёса из PyPI для встроенного CPython 3.13 x64 и их опубликованные SHA-256.
WHEELS = {
    "12/9c/c736d1961cf9ce0655278731b9430df41892ca2ded7b09dabcb340612158/piper_tts-1.8.0-cp39-abi3-win_amd64.whl":
        "5da9bfdb05dfe15da3536859d422e605483ffa6d2b3ec2c5b9593bae6b5aa6a4",
    "6f/ee/a776ccc71ba54de3739c20c7c815d9695c55db1d08e2b3c621452676c23f/onnxruntime-1.32.0-cp313-cp313-win_amd64.whl":
        "c7f9aa98036ba2a47aa041a4a8c6d0a1f7bfe1bde44c131dcd15ce334f2f148d",
    "9a/70/875f4a23bfc4731703a5835487d0d2fb999031bd415e7d17c0ae615c18b7/pathvalidate-3.3.1-py3-none-any.whl":
        "5263baab691f8e1af96092fa5137ee17df5bdfbd6cff1fcac4d6ef4bc2e1735f",
    "e8/2d/d2a548598be01649e2d46231d151a6c56d10b964d94043a335ae56ea2d92/flatbuffers-25.12.19-py2.py3-none-any.whl":
        "7634f50c427838bb021c2d66a3d1168e9d199b0607e6329399f04846d42e20b4",
    "45/74/bb9161943fb65caf24e4bb04c788f5c7815e6cb78ac595e7f46781033c82/numpy-2.5.5-cp313-cp313-win_amd64.whl":
        "e0608d1585557b68dcb6a70a41654f7536567960afad79d91752d2863b242b68",
    "63/34/ba1c580383c9eada3711951fef0795c80b829a078d72188184bcab9dd527/packaging-26.3-py3-none-any.whl":
        "d7193f7c8e4e93f444fde0262bf90af30e16fa0ad0ad44cb553c87339b23cd1c",
    "8a/55/b77bda4e5e5f5971fb51b07663694690e9afdb9402136c16a522bd621cad/protobuf-7.36.2-cp310-abi3-win_amd64.whl":
        "a300819d441e078a5608c0d3c709796bb548136058fda017ae51d425b44fd353",
}
# Относительный путь нужен библиотеке eSpeak, которая на Windows
# не открывает свой словарь по абсолютному пути с кириллицей.
PIPER_RUNNER = """\
import sys
import wave
from piper import PiperVoice, SynthesisConfig

voice = PiperVoice.load(sys.argv[1], espeak_data_dir="site-packages/piper/espeak-ng-data")
with wave.open(sys.argv[2], "wb") as output:
    voice.synthesize_wav(sys.stdin.read(), output, syn_config=SynthesisConfig(length_scale=1.08))
"""


def _download(url: str, expected: str, target: Path) -> Path:
    for attempt in range(2):
        digest = hashlib.sha256()
        try:
            with urllib.request.urlopen(url, timeout=35) as response, target.open("wb") as output:
                for chunk in iter(lambda: response.read(1024 * 1024), b""):
                    digest.update(chunk)
                    output.write(chunk)
            break
        except OSError:
            if attempt:
                raise
    if digest.hexdigest() != expected:
        raise ValueError(f"Не совпала контрольная сумма {target.name}.")
    return target


class VoicePack:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.python = directory / "runtime" / "python.exe"
        self.model = directory / MODEL
        self._install_lock = threading.Lock()

    @staticmethod
    def supported() -> bool:
        return sys.platform == "win32" and platform.machine().lower() in ("amd64", "x86_64")

    def available(self) -> bool:
        return (self.python.is_file() and self.model.is_file()
                and self.model.with_suffix(".onnx.json").is_file())

    def speak(self, text: str) -> str | None:
        if not isinstance(text, str) or not text.strip() or len(text) > 1000 or not self.available():
            return None
        return self._render(text.replace("№", "номер ").replace("→", " на "))

    @lru_cache(maxsize=12)
    def _render(self, spoken: str) -> str | None:
        try:
            with TemporaryDirectory(prefix="posadka-voice-") as temp:
                output = Path(temp) / "speech.wav"
                subprocess.run(
                    [str(self.python), "-I", "-X", "utf8", "-c", PIPER_RUNNER,
                     str(self.model), str(output)],
                    input=(spoken + "\n").encode("utf-8"),
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    cwd=self.python.parent, check=True, timeout=25,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                wav = output.read_bytes()
                if len(wav) > 44 and wav.startswith(b"RIFF"):
                    return base64.b64encode(wav).decode("ascii")
        except (OSError, subprocess.SubprocessError):
            pass
        return None


    def install(self) -> None:
        if not self.supported():
            raise OSError("Пакет голоса предназначен для Windows x64.")
        with self._install_lock:
            if self.available():
                return
            self._install_verified()

    def _install_verified(self) -> None:
        self.directory.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix="voice-download-", dir=self.directory.parent) as temp:
            scratch = Path(temp)
            staged = scratch / "denis"
            staged.mkdir()
            with ThreadPoolExecutor(max_workers=4) as workers:
                runtime_zip = workers.submit(_download, PYTHON_ZIP, PYTHON_SHA256, scratch / "python.zip")
                models = [workers.submit(_download, f"{MODEL_URL}/{name}", checksum, staged / name)
                          for name, checksum in MODEL_FILES.items()]
                wheels = [workers.submit(_download, f"{WHEEL_ROOT}/{path}", checksum, scratch / Path(path).name)
                          for path, checksum in WHEELS.items()]
                runtime = staged / "runtime"
                with ZipFile(runtime_zip.result()) as archive:
                    archive.extractall(runtime)
                (runtime / "python313._pth").write_text("python313.zip\n.\nsite-packages\n", encoding="ascii")
                for wheel in wheels:
                    with ZipFile(wheel.result()) as archive:
                        archive.extractall(runtime / "site-packages")
                for model in models:
                    model.result()
            if not VoicePack(staged).speak("Здравствуйте!"):
                raise OSError("Не удалось запустить голос «Денис».")
            try:
                staged.rename(self.directory)
            except OSError:
                if not self.available():
                    raise


if __name__ == "__main__":
    VoicePack(data_dir() / "voice-denis").install()
