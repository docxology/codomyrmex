"""Both synthesis paths build their request from the same output settings."""

import asyncio

import pytest

from codomyrmex.audio.exceptions import VoiceNotFoundError
from codomyrmex.audio.text_to_speech.models import AudioFormat, TTSConfig
from codomyrmex.audio.text_to_speech.providers import PYTTSX3_AVAILABLE
from codomyrmex.audio.text_to_speech.synthesizer import Synthesizer, _synthesis_config


def test_request_preserves_audio_output_and_applies_voice_overrides():
    defaults = TTSConfig(
        voice="base", language="es-ES", format=AudioFormat.FLAC, sample_rate=48000
    )
    request = _synthesis_config(defaults, "chosen", 0.8, 1.2, 0.7)
    assert request == TTSConfig(
        voice="chosen",
        language="es-ES",
        rate=0.8,
        pitch=1.2,
        volume=0.7,
        format=AudioFormat.FLAC,
        sample_rate=48000,
    )
    assert defaults.voice == "base"
    assert _synthesis_config(defaults, None, 1.0, 1.0, 1.0) == defaults


@pytest.mark.skipif(not PYTTSX3_AVAILABLE, reason="requires the offline speech backend")
def test_async_synthesis_passes_the_configured_voice_to_the_offline_provider():
    # The real provider checks the voice before playing or writing any audio.
    config = TTSConfig(voice="unavailable-local-test-voice", sample_rate=48000)
    synth = Synthesizer(provider="pyttsx3", config=config)
    with pytest.raises(VoiceNotFoundError, match="unavailable-local-test-voice"):
        asyncio.run(synth.synthesize_async("Example"))
    with pytest.raises(VoiceNotFoundError, match="unavailable-local-test-voice"):
        synth.synthesize("Example")
