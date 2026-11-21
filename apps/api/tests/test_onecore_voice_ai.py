import base64
from io import BytesIO
from types import SimpleNamespace

import pytest
from fastapi import HTTPException, UploadFile
from starlette.datastructures import Headers

from app.api import ai_routes as routes


class _FakeDb:
    def __init__(self):
        self.commits = 0
        self.rows = []

    def add(self, row):
        self.rows.append(row)

    def commit(self):
        self.commits += 1


class _FakeResponse:
    def __init__(self, *, payload=None, content=b""):
        self._payload = payload or {}
        self.content = content

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


def _voice_context(monkeypatch):
    monkeypatch.setattr(routes, "require_permission", lambda *_args: None)
    monkeypatch.setattr(routes, "_assert_org_ai_feature", lambda *_args: None)
    monkeypatch.setattr(routes, "_enforce_org_ai_budget", lambda *_args: None)
    monkeypatch.setattr(routes, "_configured_providers", lambda: [
        {"name": "primary", "base_url": "https://speech.example/v1",
         "api_key": "server-secret", "model": "chat-model"}
    ])
    monkeypatch.setattr(routes.settings, "integration_ai_voice_enabled", True)
    monkeypatch.setattr(routes.settings, "ai_stt_model", "whisper-1")
    monkeypatch.setattr(routes.settings, "ai_tts_model", "gpt-4o-mini-tts")
    monkeypatch.setattr(routes.settings, "ai_tts_voice", "alloy")
    monkeypatch.setattr(routes.settings, "ai_tts_voice_sw", "shimmer")
    monkeypatch.setattr(routes.settings, "ai_voice_max_upload_bytes", 1024 * 1024)
    monkeypatch.setattr(routes, "can_access_branch", lambda *_args: True)
    audit = []
    monkeypatch.setattr(
        routes, "_audit",
        lambda _db, _membership, _user, action, resource, detail:
            audit.append((action, resource, detail)),
    )
    return audit


@pytest.mark.parametrize(
    ("language", "transcript"),
    [("en", "Good morning"), ("sw", "Habari za asubuhi")],
)
def test_voice_transcription_uses_server_provider_and_audits_metadata_only(
    monkeypatch, language, transcript
):
    audit = _voice_context(monkeypatch)
    calls = []
    monkeypatch.setattr(
        routes.httpx, "post",
        lambda *args, **kwargs: calls.append((args, kwargs))
        or _FakeResponse(payload={"text": transcript}),
    )
    upload = UploadFile(
        filename="voice-input.webm",
        file=BytesIO(b"audio-bytes"),
        headers=Headers({"content-type": "audio/webm"}),
    )
    db = _FakeDb()
    result = routes.transcribe_voice(
        file=upload,
        language=language,
        x_branch_id="branch-1",
        membership=SimpleNamespace(organization_id=10),
        user=SimpleNamespace(id=20),
        db=db,
    )
    assert result == {"text": transcript, "language": language, "provider": "primary"}
    assert calls[0][0][0] == "https://speech.example/v1/audio/transcriptions"
    assert calls[0][1]["data"] == {"model": "whisper-1", "language": language}
    assert calls[0][1]["headers"]["Authorization"] == "Bearer server-secret"
    assert audit[0][0] == "onecore_ai.voice.transcribed"
    assert transcript not in audit[0][2]
    assert db.rows[0].data["voice_request"] == "transcription"
    assert transcript not in repr(db.rows[0].data)


@pytest.mark.parametrize(
    ("language", "expected_voice", "phrase"),
    [
        ("en", "alloy", "Good morning. Your report is ready."),
        ("sw", "shimmer", "Habari za asubuhi. Ripoti yako iko tayari."),
    ],
)
def test_voice_synthesis_returns_ephemeral_audio_and_selects_language_voice(
    monkeypatch, language, expected_voice, phrase
):
    audit = _voice_context(monkeypatch)
    calls = []
    monkeypatch.setattr(
        routes.httpx, "post",
        lambda *args, **kwargs: calls.append((args, kwargs))
        or _FakeResponse(content=b"ID3-audio"),
    )
    db = _FakeDb()
    response = routes.speak_voice(
        payload=routes.VoiceSpeakIn(text=phrase, language=language),
        x_branch_id="branch-1",
        membership=SimpleNamespace(organization_id=10),
        user=SimpleNamespace(id=20),
        db=db,
    )
    assert response.media_type == "audio/mpeg"
    assert response.body == b"ID3-audio"
    assert calls[0][0][0] == "https://speech.example/v1/audio/speech"
    assert calls[0][1]["json"]["voice"] == expected_voice
    assert calls[0][1]["json"]["model"] == "gpt-4o-mini-tts"
    assert audit[0][0] == "onecore_ai.voice.generated"
    assert phrase not in audit[0][2]
    assert db.rows[0].data["voice_request"] == "synthesis"


def test_voice_routes_reject_branch_outside_membership_before_provider_call(monkeypatch):
    _voice_context(monkeypatch)
    monkeypatch.setattr(routes, "can_access_branch", lambda *_args: False)
    calls = []
    monkeypatch.setattr(routes.httpx, "post", lambda *args, **kwargs: calls.append(args))
    upload = UploadFile(
        filename="voice-input.webm",
        file=BytesIO(b"audio-bytes"),
        headers=Headers({"content-type": "audio/webm"}),
    )
    with pytest.raises(HTTPException) as error:
        routes.transcribe_voice(
            file=upload,
            language="en",
            x_branch_id="foreign-branch",
            membership=SimpleNamespace(organization_id=10),
            user=SimpleNamespace(id=20),
            db=_FakeDb(),
        )
    assert error.value.status_code == 403
    assert calls == []


def test_voice_routes_are_disabled_until_provider_configuration_is_enabled(monkeypatch):
    _voice_context(monkeypatch)
    monkeypatch.setattr(routes.settings, "integration_ai_voice_enabled", False)
    with pytest.raises(HTTPException) as error:
        routes._voice_provider_config()
    assert error.value.status_code == 503


def test_voice_transcription_rejects_unsupported_audio_type(monkeypatch):
    _voice_context(monkeypatch)
    upload = UploadFile(
        filename="voice-input.exe",
        file=BytesIO(b"not-audio"),
        headers=Headers({"content-type": "application/octet-stream"}),
    )
    with pytest.raises(HTTPException) as error:
        routes.transcribe_voice(
            file=upload,
            language="en",
            x_branch_id=None,
            membership=SimpleNamespace(organization_id=10),
            user=SimpleNamespace(id=20),
            db=_FakeDb(),
        )
    assert error.value.status_code == 415



def test_voice_transcription_requires_create_permission(monkeypatch):
    _voice_context(monkeypatch)
    def deny_permission(*_args):
        raise HTTPException(403, "Create permission required")
    monkeypatch.setattr(routes, "require_permission", deny_permission)
    calls = []
    monkeypatch.setattr(routes.httpx, "post", lambda *args, **kwargs: calls.append(args))
    upload = UploadFile(
        filename="voice-input.webm",
        file=BytesIO(b"audio-bytes"),
        headers=Headers({"content-type": "audio/webm"}),
    )
    with pytest.raises(HTTPException) as error:
        routes.transcribe_voice(
            file=upload,
            language="en",
            x_branch_id=None,
            membership=SimpleNamespace(organization_id=10),
            user=SimpleNamespace(id=20),
            db=_FakeDb(),
        )
    assert error.value.status_code == 403
    assert calls == []


def test_voice_transcription_requires_active_organization_ai_entitlement(monkeypatch):
    _voice_context(monkeypatch)
    def deny_org_ai(*_args):
        raise HTTPException(403, "Organization AI entitlement required")
    monkeypatch.setattr(routes, "_assert_org_ai_feature", deny_org_ai)
    calls = []
    monkeypatch.setattr(routes.httpx, "post", lambda *args, **kwargs: calls.append(args))
    upload = UploadFile(
        filename="voice-input.webm",
        file=BytesIO(b"audio-bytes"),
        headers=Headers({"content-type": "audio/webm"}),
    )
    with pytest.raises(HTTPException) as error:
        routes.transcribe_voice(
            file=upload,
            language="en",
            x_branch_id=None,
            membership=SimpleNamespace(organization_id=10),
            user=SimpleNamespace(id=20),
            db=_FakeDb(),
        )
    assert error.value.status_code == 403
    assert calls == []



@pytest.mark.parametrize(
    ("language", "transcript"),
    [("en", "Good morning"), ("sw", "Habari za asubuhi")],
)
def test_gemini_native_transcription_uses_generate_content_and_existing_api_key(
    monkeypatch, language, transcript
):
    _voice_context(monkeypatch)
    monkeypatch.setattr(routes.settings, "ai_provider", "gemini")
    monkeypatch.setattr(routes.settings, "ai_stt_model", "gemini-3.5-transcribe")
    monkeypatch.setattr(routes, "_configured_providers", lambda: [{
        "name": "gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "api_key": "existing-gemini-secret",
        "model": "existing-chat-model",
    }])
    calls = []
    monkeypatch.setattr(
        routes.httpx, "post",
        lambda *args, **kwargs: calls.append((args, kwargs))
        or _FakeResponse(payload={"candidates": [{"content": {"parts": [{"text": transcript}]}}]}),
    )
    upload = UploadFile(
        filename="voice-input.webm",
        file=BytesIO(b"audio-bytes"),
        headers=Headers({"content-type": "audio/webm"}),
    )
    result = routes.transcribe_voice(
        file=upload, language=language, x_branch_id=None,
        membership=SimpleNamespace(organization_id=10),
        user=SimpleNamespace(id=20), db=_FakeDb(),
    )
    assert result["text"] == transcript
    assert calls[0][0][0] == (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "gemini-3.5-transcribe:generateContent"
    )
    assert calls[0][1]["headers"]["x-goog-api-key"] == "existing-gemini-secret"
    parts = calls[0][1]["json"]["contents"][0]["parts"]
    assert parts[1]["inlineData"]["mimeType"] == "audio/webm"
    assert base64.b64decode(parts[1]["inlineData"]["data"]) == b"audio-bytes"
    assert language == result["language"]


@pytest.mark.parametrize("language", ["en", "sw"])
def test_gemini_native_tts_uses_kore_and_returns_playable_wav(monkeypatch, language):
    _voice_context(monkeypatch)
    monkeypatch.setattr(routes.settings, "ai_provider", "gemini")
    monkeypatch.setattr(routes.settings, "ai_tts_model", "gemini-3.8-flash-tts")
    monkeypatch.setattr(routes.settings, "ai_tts_voice", "Kore")
    monkeypatch.setattr(routes.settings, "ai_tts_voice_sw", "Kore")
    monkeypatch.setattr(routes, "_configured_providers", lambda: [{
        "name": "gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "api_key": "existing-gemini-secret",
        "model": "existing-chat-model",
    }])
    pcm = b"\x00\x00" * 24
    calls = []
    monkeypatch.setattr(
        routes.httpx, "post",
        lambda *args, **kwargs: calls.append((args, kwargs))
        or _FakeResponse(payload={"candidates": [{"content": {"parts": [{
            "inlineData": {"mimeType": "audio/L16;codec=pcm;rate=24000",
                           "data": base64.b64encode(pcm).decode("ascii")}
        }]}}]}),
    )
    response = routes.speak_voice(
        payload=routes.VoiceSpeakIn(text="Habari za asubuhi", language=language),
        x_branch_id=None, membership=SimpleNamespace(organization_id=10),
        user=SimpleNamespace(id=20), db=_FakeDb(),
    )
    assert response.media_type == "audio/wav"
    assert response.body.startswith(b"RIFF")
    assert calls[0][0][0] == (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "gemini-3.8-flash-tts:generateContent"
    )
    assert calls[0][1]["headers"]["x-goog-api-key"] == "existing-gemini-secret"
    config = calls[0][1]["json"]["generationConfig"]
    assert config["responseModalities"] == ["AUDIO"]
    assert config["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"] == "Kore"
    assert config["speechConfig"]["languageCode"] == ("sw-KE" if language == "sw" else "en-US")
