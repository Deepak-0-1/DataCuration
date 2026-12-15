"""Unit and integration tests for the Flam Indic curation pipeline."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

from src.cli import run_pipeline
from src.dedup import StreamingDeduper
from src.langid import detect_lang
from src.normalize import normalize_text
from src.pii import redact_pii
from src.quality import check_quality


def test_normalize_text() -> None:
    raw = "\ufeff  नमस्ते\u200b   दुनिया\u00a0“hello” — 2024 \n\n\n\n line2  "
    norm = normalize_text(raw)
    assert norm == 'नमस्ते दुनिया "hello" - 2024\n\nline2'


def test_detect_lang() -> None:
    assert detect_lang("भारत एक महान देश है और यहाँ कई भाषाएँ बोली जाती हैं।") == "hi"
    assert detect_lang("यह बहुत अच्छा smartphone है और इसकी battery life भी बढ़िया है।") == "hi"
    assert detect_lang("yaar aaj ka mausam bahut accha hai, chal chai peete hain") == "hi-Latn"
    assert detect_lang("The quick brown fox jumps over the lazy dog.") == "en"
    assert detect_lang("12345 67890 !!!") == "other"


def test_quality_guards() -> None:
    assert check_quality("अधजल गगरी छलकत जाए")[0] is True  # short proverb
    assert check_quality("2021 100 200\n2022 150 250")[0] is True  # numeric table
    assert check_quality("bad \ufffd encoding")[0] is False
    assert check_quality("<div><span><p><a></a></p></span></div>")[0] is False
    assert check_quality("aaaaaaaaaaaaaaa")[0] is False


def test_pii_redaction() -> None:
    text = "Call +91 9876543210 or email test.user@example.com. PAN ABCDE1234F, Aadhaar 2345 6789 0123. Year 2024, PIN 110001."
    redacted, counts = redact_pii(text)
    assert "<PHONE>" in redacted
    assert "<EMAIL>" in redacted
    assert "<PAN>" in redacted
    assert "<AADHAAR>" in redacted
    assert "2024" in redacted
    assert "110001" in redacted
    assert counts == {"email": 1, "pan": 1, "aadhaar": 1, "phone": 1}


def test_dedup() -> None:
    d = StreamingDeduper(threshold=0.80)
    assert d.check_and_add("1", "यह एक परीक्षण वाक्य है जो बहुत महत्वपूर्ण है।")[0] is False
    assert d.check_and_add("2", "यह एक परीक्षण वाक्य है जो बहुत महत्वपूर्ण है।")[0] is True
    assert d.check_and_add("3", "यह एक परीक्षण वाक्य है जो बहुत ही महत्वपूर्ण है।")[0] is True


def test_end_to_end_determinism(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    raw.mkdir()
    sample = raw / "sample.jsonl"
    sample.write_text(
        "\n".join([
            json.dumps({"text": "भारत की राजधानी नई दिल्ली है और यह एक ऐतिहासिक शहर है।"}),
            "{malformed json",
            json.dumps({"text": "yaar aaj office mein bahut kaam hai, shaam ko milte hain."}),
        ]),
        encoding="utf-8",
    )
    out1 = tmp_path / "out1"
    out2 = tmp_path / "out2"
    run_pipeline(raw, out1)
    run_pipeline(raw, out2)

    with gzip.open(out1 / "clean" / "part-00000.jsonl.gz", "rt", encoding="utf-8") as f1, \
         gzip.open(out2 / "clean" / "part-00000.jsonl.gz", "rt", encoding="utf-8") as f2:
        assert f1.read() == f2.read()
