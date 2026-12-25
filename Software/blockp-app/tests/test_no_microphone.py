"""The microphone block: the self-check notices any audio input, and deploy.py sends the block to the sign.
tests/system/no_microphone.sh tries the block itself, on a real Linux sound system."""
import asyncio, io, json, sys, tarfile
from pathlib import Path
from types import SimpleNamespace

import pytest

import hw

SOFTWARE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SOFTWARE))
import deploy  # noqa: E402


def devices(tmp_path, *names):
    (tmp_path / "snd").mkdir()
    for n in names:
        (tmp_path / n).touch()
    return hw.microphones(str(tmp_path))


def test_playback_only_is_clean(tmp_path):
    assert devices(tmp_path, "snd/controlC1", "snd/pcmC1D0p", "snd/pcmC0D3p", "snd/timer", "snd/seq", "snd/hwC0D0") == []


@pytest.mark.parametrize("name", ["snd/pcmC1D0c", "snd/pcmC12D31c", "dsp", "dsp1", "adsp", "audio"])
def test_any_input_is_noticed(tmp_path, name):
    assert [Path(p).name for p in devices(tmp_path, "snd/pcmC1D0p", name)] == [Path(name).name]


def test_no_sound_at_all_is_clean(tmp_path):
    assert hw.microphones(str(tmp_path / "missing")) == []


@pytest.mark.parametrize("found,ok", [([], True), (["/dev/snd/pcmC1D0c"], False)])
def test_self_check_line(monkeypatch, found, ok):
    async def ph():
        return {"flags": None, "temp_c": None}

    async def synced():
        return True
    monkeypatch.setattr(hw, "power_and_heat", ph)
    monkeypatch.setattr(hw, "clock_synced", synced)
    monkeypatch.setattr(hw, "microphones", lambda: found)
    c = asyncio.run(hw.self_check(SimpleNamespace(bus=None), SimpleNamespace(connected=False)))["Microphones"]
    assert c["ok"] is ok and all(p in c["detail"] for p in found)


def test_deploy_sends_the_block_with_linux_line_endings():
    with tarfile.open(fileobj=io.BytesIO(deploy.archive())) as tar:
        files = {m.name: tar.extractfile(m).read() for m in tar.getmembers() if "no-microphone" in m.name}
    names = {Path(n).name for n in files}
    assert names == {"install.sh", "72-blockp-no-microphone.rules", "90-blockp-no-microphone.conf", "blockp-no-microphone.json"}
    assert not any(b"\r" in data for data in files.values())
    policy = json.loads(files["pi-setup/no-microphone/blockp-no-microphone.json"])
    assert policy == {"AudioCaptureAllowed": False, "VideoCaptureAllowed": False}
    assert all(n.encode() in files["pi-setup/no-microphone/install.sh"] for n in names - {"install.sh"})
    assert "pi-setup/no-microphone/install.sh" in deploy.REMOTE
