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

import importlib.util
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from click.testing import CliRunner


def _load_commands_module(monkeypatch):
    repo_root = Path(__file__).resolve().parents[4]

    api_pkg = ModuleType("api")
    api_pkg.__path__ = [str(repo_root / "api")]
    monkeypatch.setitem(sys.modules, "api", api_pkg)

    db_pkg = ModuleType("api.db")
    db_pkg.__path__ = [str(repo_root / "api" / "db")]
    monkeypatch.setitem(sys.modules, "api.db", db_pkg)

    services_mod = ModuleType("api.db.services")

    class _StubUserService:
        @staticmethod
        def query(**_kwargs):
            return []

        @staticmethod
        def update_user(_user_id, _payload):
            return True

    services_mod.UserService = _StubUserService
    monkeypatch.setitem(sys.modules, "api.db.services", services_mod)

    quart_mod = ModuleType("quart")
    quart_mod.Quart = object
    monkeypatch.setitem(sys.modules, "quart", quart_mod)

    werkzeug_pkg = ModuleType("werkzeug")
    security_mod = ModuleType("werkzeug.security")
    security_mod.generate_password_hash = lambda value: f"hash:{value}"
    monkeypatch.setitem(sys.modules, "werkzeug", werkzeug_pkg)
    monkeypatch.setitem(sys.modules, "werkzeug.security", security_mod)

    common_pkg = ModuleType("common")
    common_pkg.__path__ = [str(repo_root / "common")]
    monkeypatch.setitem(sys.modules, "common", common_pkg)

    constants_path = repo_root / "common" / "constants.py"
    constants_spec = importlib.util.spec_from_file_location("common.constants", constants_path)
    constants_module = importlib.util.module_from_spec(constants_spec)
    monkeypatch.setitem(sys.modules, "common.constants", constants_module)
    constants_spec.loader.exec_module(constants_module)

    settings_mod = ModuleType("common.settings")
    settings_mod.OAUTH_CONFIG = {}
    common_pkg.settings = settings_mod
    monkeypatch.setitem(sys.modules, "common.settings", settings_mod)

    apps_pkg = ModuleType("api.apps")
    apps_pkg.__path__ = []
    monkeypatch.setitem(sys.modules, "api.apps", apps_pkg)

    auth_pkg = ModuleType("api.apps.auth")
    auth_pkg.__path__ = []
    monkeypatch.setitem(sys.modules, "api.apps.auth", auth_pkg)

    dingtalk_mod = ModuleType("api.apps.auth.dingtalk")

    class _StubDingTalkAuthClient:
        def __init__(self, config):
            self.config = config

        def list_active_user_emails(self):
            return set()

    dingtalk_mod.DingTalkAuthClient = _StubDingTalkAuthClient
    monkeypatch.setitem(sys.modules, "api.apps.auth.dingtalk", dingtalk_mod)

    module_name = "test_commands_unit_module"
    module_path = repo_root / "api" / "utils" / "commands.py"
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, module_name, module)
    spec.loader.exec_module(module)
    return module, settings_mod


@pytest.mark.p2
def test_sync_dingtalk_users_requires_config_unit(monkeypatch):
    module, _settings_mod = _load_commands_module(monkeypatch)

    runner = CliRunner()
    result = runner.invoke(module.sync_dingtalk_users)

    assert result.exit_code != 0
    assert "oauth.dingtalk config is missing" in result.output


@pytest.mark.p2
def test_sync_dingtalk_users_dry_run_and_disable_flow_unit(monkeypatch):
    module, settings_mod = _load_commands_module(monkeypatch)
    settings_mod.OAUTH_CONFIG = {
        "dingtalk": {
            "type": "dingtalk",
            "client_id": "cid",
            "client_secret": "secret",
            "redirect_uri": "https://app.example/api/v1/auth/oauth/dingtalk/callback",
        }
    }

    apps_pkg = ModuleType("api.apps")
    apps_pkg.__path__ = []
    monkeypatch.setitem(sys.modules, "api.apps", apps_pkg)

    auth_pkg = ModuleType("api.apps.auth")
    auth_pkg.__path__ = []
    monkeypatch.setitem(sys.modules, "api.apps.auth", auth_pkg)

    dingtalk_mod = ModuleType("api.apps.auth.dingtalk")

    class _StubDingTalkAuthClient:
        def __init__(self, config):
            self.config = config

        def list_active_user_emails(self):
            return {"keep@example.com"}

    dingtalk_mod.DingTalkAuthClient = _StubDingTalkAuthClient
    monkeypatch.setitem(sys.modules, "api.apps.auth.dingtalk", dingtalk_mod)

    queried = {}
    update_calls = []

    local_users = [
        SimpleNamespace(id="u-keep", email="keep@example.com", is_active="1"),
        SimpleNamespace(id="u-disable", email="gone@example.com", is_active="1"),
        SimpleNamespace(id="u-inactive", email="inactive@example.com", is_active="0"),
        SimpleNamespace(id="u-missing", email="", is_active="1"),
    ]

    def _query_users(**kwargs):
        queried.update(kwargs)
        return local_users

    def _update_user(user_id, payload):
        update_calls.append((user_id, payload))
        for user in local_users:
            if user.id == user_id:
                user.is_active = payload["is_active"]
                user.access_token = payload["access_token"]
        return True

    monkeypatch.setattr(module.UserService, "query", _query_users)
    monkeypatch.setattr(module.UserService, "update_user", _update_user)
    monkeypatch.setattr(module.secrets, "token_hex", lambda _n: "deadbeef")

    runner = CliRunner()
    dry_run = runner.invoke(module.sync_dingtalk_users, ["--dry-run"])
    assert dry_run.exit_code == 0
    assert queried == {"login_channel": "dingtalk", "status": module.StatusEnum.VALID.value}
    assert "[dry-run] would disable gone@example.com" in dry_run.output
    assert "disabled=1" in dry_run.output
    assert "skipped_inactive=1" in dry_run.output
    assert "missing_email=1" in dry_run.output
    assert update_calls == []

    real_run = runner.invoke(module.sync_dingtalk_users)
    assert real_run.exit_code == 0
    assert "disabled gone@example.com" in real_run.output
    assert update_calls == [
        (
            "u-disable",
            {
                "is_active": module.ActiveEnum.INACTIVE.value,
                "access_token": "INVALID_deadbeef",
            },
        )
    ]

    repeat_run = runner.invoke(module.sync_dingtalk_users)
    assert repeat_run.exit_code == 0
    assert "disabled=0" in repeat_run.output
    assert len(update_calls) == 1
