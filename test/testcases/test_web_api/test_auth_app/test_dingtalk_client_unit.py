#
#  Copyright 2026 The InfiniFlow Authors. All Rights Reserved.
#
#  Licensed under the Apache License, Version 2.0 (the "License");
#  you may not use this file except in compliance with the License.
#  You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
#  Unless required by applicable law or agreed to in writing, software
#  distributed under the License is distributed on an "AS IS" BASIS,
#  WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#  See the License for the specific language governing permissions and
#  limitations under the License.
#

import asyncio
import importlib.util
import sys
import urllib.parse
from pathlib import Path
from types import ModuleType

import pytest


class _FakeResponse:
    def __init__(self, payload=None, err=None):
        self._payload = payload or {}
        self._err = err

    def raise_for_status(self):
        if self._err:
            raise self._err

    def json(self):
        return self._payload


def _load_dingtalk_module(monkeypatch):
    repo_root = Path(__file__).resolve().parents[4]

    common_pkg = ModuleType("common")
    common_pkg.__path__ = [str(repo_root / "common")]
    monkeypatch.setitem(sys.modules, "common", common_pkg)

    http_client_mod = ModuleType("common.http_client")

    async def _default_async_request(*_args, **_kwargs):
        return _FakeResponse({})

    def _default_sync_request(*_args, **_kwargs):
        return _FakeResponse({})

    http_client_mod.async_request = _default_async_request
    http_client_mod.sync_request = _default_sync_request
    monkeypatch.setitem(sys.modules, "common.http_client", http_client_mod)

    api_pkg = ModuleType("api")
    api_pkg.__path__ = [str(repo_root / "api")]
    apps_pkg = ModuleType("api.apps")
    apps_pkg.__path__ = [str(repo_root / "api" / "apps")]
    auth_pkg = ModuleType("api.apps.auth")
    auth_pkg.__path__ = [str(repo_root / "api" / "apps" / "auth")]

    monkeypatch.setitem(sys.modules, "api", api_pkg)
    monkeypatch.setitem(sys.modules, "api.apps", apps_pkg)
    monkeypatch.setitem(sys.modules, "api.apps.auth", auth_pkg)

    for mod_name in ["api.apps.auth.oauth", "api.apps.auth.dingtalk"]:
        sys.modules.pop(mod_name, None)

    oauth_path = repo_root / "api" / "apps" / "auth" / "oauth.py"
    oauth_spec = importlib.util.spec_from_file_location("api.apps.auth.oauth", oauth_path)
    oauth_module = importlib.util.module_from_spec(oauth_spec)
    monkeypatch.setitem(sys.modules, "api.apps.auth.oauth", oauth_module)
    oauth_spec.loader.exec_module(oauth_module)

    dingtalk_path = repo_root / "api" / "apps" / "auth" / "dingtalk.py"
    dingtalk_spec = importlib.util.spec_from_file_location("api.apps.auth.dingtalk", dingtalk_path)
    dingtalk_module = importlib.util.module_from_spec(dingtalk_spec)
    monkeypatch.setitem(sys.modules, "api.apps.auth.dingtalk", dingtalk_module)
    dingtalk_spec.loader.exec_module(dingtalk_module)
    return dingtalk_module


def _base_config():
    return {
        "type": "dingtalk",
        "client_id": "ding-client",
        "client_secret": "ding-secret",
        "redirect_uri": "https://app.example/api/v1/auth/oauth/dingtalk/callback",
        "corp_id": "dingcorp123",
        "scope": "openid corpid",
    }


@pytest.mark.p2
def test_dingtalk_client_sync_matrix_unit(monkeypatch):
    dingtalk_module = _load_dingtalk_module(monkeypatch)
    client = dingtalk_module.DingTalkAuthClient(_base_config())

    auth_url = client.get_authorization_url(state="state-1")
    parsed = urllib.parse.urlparse(auth_url)
    query = urllib.parse.parse_qs(parsed.query)
    assert parsed.scheme == "https"
    assert query["client_id"] == ["ding-client"]
    assert query["redirect_uri"] == ["https://app.example/api/v1/auth/oauth/dingtalk/callback"]
    assert query["response_type"] == ["code"]
    assert query["scope"] == ["openid corpid"]
    assert query["corpId"] == ["dingcorp123"]
    assert query["state"] == ["state-1"]

    calls = []

    def _fake_sync_request(method, url, json=None, headers=None, timeout=None):
        calls.append((method, url, json, headers, timeout))
        if url == client.token_url:
            return _FakeResponse({"accessToken": "user-token", "refreshToken": "refresh-token", "expireIn": 7200})
        if url == client.userinfo_url:
            return _FakeResponse({"result": {"unionId": "union-1", "nick": "Alice"}})
        if url == client.app_access_token_url:
            return _FakeResponse({"accessToken": "app-token"})
        if url == client._build_contact_user_url("union-1"):
            return _FakeResponse(
                {"result": {"orgEmail": "alice@example.com", "name": "Alice CN", "avatarUrl": "https://avatar.example/alice.png"}}
            )
        raise AssertionError(f"Unexpected request: {method} {url}")

    monkeypatch.setattr(dingtalk_module, "sync_request", _fake_sync_request)

    token_info = client.exchange_code_for_token("code-1")
    assert token_info["access_token"] == "user-token"
    assert token_info["refresh_token"] == "refresh-token"
    assert token_info["expires_in"] == 7200
    assert calls[0][0] == "POST"
    assert calls[0][2] == {
        "clientId": "ding-client",
        "clientSecret": "ding-secret",
        "code": "code-1",
        "grantType": "authorization_code",
    }

    user_info = client.fetch_user_info("user-token")
    assert user_info.to_dict() == {
        "email": "alice@example.com",
        "username": "union-1",
        "nickname": "Alice",
        "avatar_url": "https://avatar.example/alice.png",
    }
    assert calls[1][3]["x-acs-dingtalk-access-token"] == "user-token"
    assert calls[2][2] == {"appKey": "ding-client", "appSecret": "ding-secret"}


@pytest.mark.p2
def test_dingtalk_client_async_matrix_unit(monkeypatch):
    dingtalk_module = _load_dingtalk_module(monkeypatch)
    client = dingtalk_module.DingTalkAuthClient(_base_config())

    async def _fake_async_request(method, url, json=None, headers=None, **kwargs):
        _ = kwargs.get("timeout")
        if url == client.token_url:
            return _FakeResponse({"accessToken": "async-user-token"})
        if url == client.userinfo_url:
            return _FakeResponse(
                {
                    "result": {
                        "email": "async@example.com",
                        "userId": "ding-user-1",
                        "name": "Async User",
                        "avatarUrl": "https://avatar.example/async.png",
                    }
                }
            )
        raise AssertionError(f"Unexpected request: {method} {url}")

    monkeypatch.setattr(dingtalk_module, "async_request", _fake_async_request)

    token_info = asyncio.run(client.async_exchange_code_for_token("code-async"))
    assert token_info["access_token"] == "async-user-token"

    user_info = asyncio.run(client.async_fetch_user_info("async-user-token"))
    assert user_info.to_dict() == {
        "email": "async@example.com",
        "username": "ding-user-1",
        "nickname": "Async User",
        "avatar_url": "https://avatar.example/async.png",
    }


@pytest.mark.p2
def test_dingtalk_client_wraps_token_and_userinfo_failures_unit(monkeypatch):
    dingtalk_module = _load_dingtalk_module(monkeypatch)
    client = dingtalk_module.DingTalkAuthClient(_base_config())

    monkeypatch.setattr(
        dingtalk_module,
        "sync_request",
        lambda *_args, **_kwargs: _FakeResponse(err=RuntimeError("boom")),
    )

    with pytest.raises(ValueError, match="Failed to exchange authorization code for token: boom"):
        client.exchange_code_for_token("code-2")

    with pytest.raises(ValueError, match="Failed to fetch DingTalk user info: boom"):
        client.fetch_user_info("access-2")
