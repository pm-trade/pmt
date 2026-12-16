"""Tests for opt-in Polymarket V2 builder_code attribution across pmtrader."""

from __future__ import annotations

import logging
import sys
from types import SimpleNamespace

import pytest

from pilot2 import execution
from polymarket import clob_v2
from polymarket.builder_config import resolve_optional_builder_config


def _install_fake_sdk(monkeypatch):
    captured: dict = {}

    class FakeBuilderConfig:
        def __init__(self, builder_code: str):
            self.builder_code = builder_code

    class FakeApiCreds:
        def __init__(self, api_key: str, api_secret: str, api_passphrase: str):
            self.api_key = api_key
            self.api_secret = api_secret
            self.api_passphrase = api_passphrase

    class FakeClobClient:
        def __init__(self, **kwargs):
            captured.clear()
            captured.update(kwargs)
            self.builder_config = kwargs.get("builder_config")

        def create_or_derive_api_key(self):
            return FakeApiCreds(api_key="k", api_secret="s", api_passphrase="p")

        def set_api_creds(self, _creds):
            pass

    monkeypatch.setattr(clob_v2, "_install_sigv4_patch_once", lambda: None)

    monkeypatch.setitem(
        sys.modules,
        "py_clob_client_v2",
        SimpleNamespace(
            ApiCreds=FakeApiCreds,
            ClobClient=FakeClobClient,
            BuilderConfig=FakeBuilderConfig,
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "py_clob_client_v2.clob_types",
        SimpleNamespace(BuilderConfig=FakeBuilderConfig),
    )
    return captured, FakeBuilderConfig


def test_unset_builder_code_is_silent_noop(monkeypatch, caplog, tmp_path):
    captured, _ = _install_fake_sdk(monkeypatch)
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path)
    monkeypatch.setenv("PMPROXY_URL", "https://proxy.example.com")
    monkeypatch.setenv("PM_PRIVATE_KEY", "0x" + "11" * 32)
    monkeypatch.setenv("PM_FUNDER_ADDRESS", "0x" + "22" * 20)
    monkeypatch.delenv("PM_BUILDER_CODE", raising=False)
    monkeypatch.delenv("POLYMARKET_BUILDER_CODE", raising=False)
    monkeypatch.delenv("POLY_BUILDER_CODE", raising=False)

    with caplog.at_level(logging.WARNING):
        c1 = clob_v2.create_authenticated_clob_v2()
        assert "builder_config" not in captured
        assert c1.builder_config is None

        c2 = execution.build_client(
            {
                "PM_PRIVATE_KEY": "0x" + "11" * 32,
                "PM_FUNDER_ADDRESS": "0x" + "22" * 20,
                "PM_SIGNATURE_TYPE": "3",
            }
        )
        assert "builder_config" not in captured
        assert c2.builder_config is None

    assert not caplog.records


@pytest.mark.parametrize(
    ("env_name", "raw"),
    [
        ("PM_BUILDER_CODE", "0x" + "AbCd1234" * 8),
        ("POLYMARKET_BUILDER_CODE", "0X" + "AbCd1234" * 8),
        ("POLY_BUILDER_CODE", "AbCd1234" * 8),
    ],
)
def test_valid_builder_code_variants_across_both_clients(
    monkeypatch, tmp_path, env_name, raw
):
    captured, FakeBuilderConfig = _install_fake_sdk(monkeypatch)
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path)
    monkeypatch.setenv("PMPROXY_URL", "https://proxy.example.com")
    monkeypatch.setenv("PM_PRIVATE_KEY", "0x" + "11" * 32)
    monkeypatch.setenv("PM_FUNDER_ADDRESS", "0x" + "22" * 20)
    for k in ("PM_BUILDER_CODE", "POLYMARKET_BUILDER_CODE", "POLY_BUILDER_CODE"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv(env_name, raw)

    expected = "0x" + ("abcd1234" * 8)

    c1 = clob_v2.create_authenticated_clob_v2()
    assert isinstance(captured.get("builder_config"), FakeBuilderConfig)
    assert c1.builder_config.builder_code == expected

    c2 = execution.build_client(
        {
            "PM_PRIVATE_KEY": "0x" + "11" * 32,
            "PM_FUNDER_ADDRESS": "0x" + "22" * 20,
            "PM_SIGNATURE_TYPE": "3",
            env_name: raw,
        }
    )
    assert isinstance(captured.get("builder_config"), FakeBuilderConfig)
    assert c2.builder_config.builder_code == expected


@pytest.mark.parametrize(
    "bad",
    [
        "0x" + "0" * 64,
        "0" * 64,
        "0x1234",
        "not-hex",
    ],
)
def test_invalid_or_zero_builder_code_warns_and_omits(monkeypatch, caplog, bad):
    captured, _ = _install_fake_sdk(monkeypatch)
    with caplog.at_level(logging.WARNING):
        c = execution.build_client(
            {
                "PM_PRIVATE_KEY": "0x" + "11" * 32,
                "PM_FUNDER_ADDRESS": "0x" + "22" * 20,
                "PM_SIGNATURE_TYPE": "3",
                "PM_BUILDER_CODE": bad,
            }
        )
    assert "builder_config" not in captured
    assert c.builder_config is None
    assert any("builder code" in r.message.lower() for r in caplog.records)


def test_real_py_clob_client_v2_instantiation():
    from py_clob_client_v2 import ClobClient
    from py_clob_client_v2.clob_types import BuilderConfig

    cfg = resolve_optional_builder_config({"PM_BUILDER_CODE": "0x" + "ef" * 32})
    assert isinstance(cfg, BuilderConfig)
    c_set = ClobClient(
        host="https://clob.polymarket.com",
        chain_id=137,
        key="0x" + "11" * 32,
        signature_type=1,
        funder="0x" + "22" * 20,
        builder_config=cfg,
    )
    assert c_set.builder_config.builder_code == "0x" + ("ef" * 32)

    assert resolve_optional_builder_config({}) is None
    c_unset = ClobClient(
        host="https://clob.polymarket.com",
        chain_id=137,
        key="0x" + "11" * 32,
        signature_type=1,
        funder="0x" + "22" * 20,
    )
    assert getattr(c_unset, "builder_config", None) is None
