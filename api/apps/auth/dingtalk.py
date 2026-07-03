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

from __future__ import annotations

from collections import deque
import urllib.parse

import httpx

from common.http_client import async_request, sync_request
from .oauth import OAuthClient, UserInfo


class DingTalkAuthClient(OAuthClient):
    DEFAULT_AUTHORIZATION_URL = "https://login.dingtalk.com/oauth2/auth"
    DEFAULT_USER_ACCESS_TOKEN_URL = "https://api.dingtalk.com/v1.0/oauth2/userAccessToken"
    DEFAULT_APP_ACCESS_TOKEN_URL = "https://api.dingtalk.com/v1.0/oauth2/accessToken"
    DEFAULT_USERINFO_URL = "https://api.dingtalk.com/v1.0/contact/users/me"
    DEFAULT_CONTACT_USER_URL = "https://api.dingtalk.com/v1.0/contact/users/{union_id}"
    DEFAULT_DEPARTMENT_LIST_URL = "https://oapi.dingtalk.com/topapi/v2/department/listsub"
    DEFAULT_DEPARTMENT_USER_LIST_URL = "https://oapi.dingtalk.com/topapi/v2/user/list"
    DEFAULT_USER_DETAIL_URL = "https://oapi.dingtalk.com/topapi/v2/user/get"
    DEFAULT_SCOPE = "openid"
    DEFAULT_ROOT_DEPARTMENT_ID = 1

    def __init__(self, config):
        config = dict(config)
        config.setdefault("authorization_url", self.DEFAULT_AUTHORIZATION_URL)
        config.setdefault("token_url", self.DEFAULT_USER_ACCESS_TOKEN_URL)
        config.setdefault("userinfo_url", self.DEFAULT_USERINFO_URL)
        config.setdefault("scope", self.DEFAULT_SCOPE)
        super().__init__(config)
        self.corp_id = config.get("corp_id")
        self.app_access_token_url = config.get("app_access_token_url", self.DEFAULT_APP_ACCESS_TOKEN_URL)
        self.contact_user_url = config.get("contact_user_url", self.DEFAULT_CONTACT_USER_URL)
        self.department_list_url = config.get("department_list_url", self.DEFAULT_DEPARTMENT_LIST_URL)
        self.department_user_list_url = config.get("department_user_list_url", self.DEFAULT_DEPARTMENT_USER_LIST_URL)
        self.user_detail_url = config.get("user_detail_url", self.DEFAULT_USER_DETAIL_URL)
        self.root_department_id = int(config.get("root_department_id", self.DEFAULT_ROOT_DEPARTMENT_ID))

    def get_authorization_url(self, state=None):
        params = {
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "response_type": "code",
        }
        if self.scope:
            params["scope"] = self.scope
        if self.corp_id:
            params["corpId"] = self.corp_id
        if state:
            params["state"] = state
        return f"{self.authorization_url}?{urllib.parse.urlencode(params)}"

    def exchange_code_for_token(self, code):
        try:
            payload = {
                "clientId": self.client_id,
                "clientSecret": self.client_secret,
                "code": code,
                "grantType": "authorization_code",
            }
            response = sync_request(
                "POST",
                self.token_url,
                json=payload,
                headers={"Accept": "application/json"},
                timeout=self.http_request_timeout,
            )
            response.raise_for_status()
            return self._normalize_token_response(response.json())
        except Exception as e:
            raise ValueError(f"Failed to exchange authorization code for token: {e}")

    async def async_exchange_code_for_token(self, code):
        payload = {
            "clientId": self.client_id,
            "clientSecret": self.client_secret,
            "code": code,
            "grantType": "authorization_code",
        }
        try:
            response = await async_request(
                "POST",
                self.token_url,
                json=payload,
                headers={"Accept": "application/json"},
                timeout=self.http_request_timeout,
            )
            response.raise_for_status()
            return self._normalize_token_response(response.json())
        except Exception as e:
            raise ValueError(f"Failed to exchange authorization code for token: {e}")

    def fetch_user_info(self, access_token, **kwargs):
        try:
            response = sync_request(
                "GET",
                self.userinfo_url,
                headers=self._build_access_headers(access_token),
                timeout=self.http_request_timeout,
            )
            response.raise_for_status()
            user_info = self._unwrap_response(response.json())
            if not self._extract_email(user_info):
                user_info.update(self._fetch_missing_user_info(user_info))
            return self.normalize_user_info(user_info)
        except Exception as e:
            raise ValueError(f"Failed to fetch DingTalk user info: {e}")

    async def async_fetch_user_info(self, access_token, **kwargs):
        try:
            response = await async_request(
                "GET",
                self.userinfo_url,
                headers=self._build_access_headers(access_token),
                timeout=self.http_request_timeout,
            )
            response.raise_for_status()
            user_info = self._unwrap_response(response.json())
            if not self._extract_email(user_info):
                user_info.update(await self._async_fetch_missing_user_info(user_info))
            return self.normalize_user_info(user_info)
        except Exception as e:
            raise ValueError(f"Failed to fetch DingTalk user info: {e}")

    def get_app_access_token(self):
        try:
            response = sync_request(
                "POST",
                self.app_access_token_url,
                json={
                    "appKey": self.client_id,
                    "appSecret": self.client_secret,
                },
                headers={"Accept": "application/json"},
                timeout=self.http_request_timeout,
            )
            response.raise_for_status()
            return self._extract_access_token(response.json(), context="app access token")
        except Exception as e:
            raise ValueError(f"Failed to fetch DingTalk app access token: {e}")

    async def async_get_app_access_token(self):
        try:
            response = await async_request(
                "POST",
                self.app_access_token_url,
                json={
                    "appKey": self.client_id,
                    "appSecret": self.client_secret,
                },
                headers={"Accept": "application/json"},
                timeout=self.http_request_timeout,
            )
            response.raise_for_status()
            return self._extract_access_token(response.json(), context="app access token")
        except Exception as e:
            raise ValueError(f"Failed to fetch DingTalk app access token: {e}")

    def list_active_user_emails(self):
        access_token = self.get_app_access_token()
        active_emails: set[str] = set()
        seen_users: set[str] = set()

        for department_id in self._collect_department_ids(access_token):
            for user_stub in self._list_department_users(access_token, department_id):
                if not self._is_user_active(user_stub):
                    continue

                email = self._extract_email(user_stub)
                if email:
                    active_emails.add(email)
                    continue

                user_key = self._user_cache_key(user_stub)
                if not user_key or user_key in seen_users:
                    continue
                seen_users.add(user_key)

                detail = self._fetch_directory_user_detail(access_token, user_stub)
                if not self._is_user_active(detail):
                    continue

                email = self._extract_email(detail)
                if email:
                    active_emails.add(email)

        return active_emails

    def normalize_user_info(self, user_info):
        email = self._extract_email(user_info)
        username = (
            user_info.get("userid")
            or user_info.get("userId")
            or user_info.get("unionId")
            or user_info.get("unionid")
            or (str(email).split("@")[0] if email else "")
        )
        nickname = (
            user_info.get("nick")
            or user_info.get("name")
            or user_info.get("nickname")
            or user_info.get("displayName")
            or username
        )
        avatar_url = (
            user_info.get("avatarUrl")
            or user_info.get("avatar")
            or user_info.get("avatar_url")
            or user_info.get("picture")
            or ""
        )
        return UserInfo(email=email, username=username, nickname=nickname, avatar_url=avatar_url)

    @staticmethod
    def _normalize_token_response(payload):
        normalized = dict(payload)
        access_token = payload.get("access_token") or payload.get("accessToken")
        if not access_token:
            raise ValueError("DingTalk token response does not contain accessToken")
        normalized.setdefault("access_token", access_token)
        if payload.get("refreshToken"):
            normalized.setdefault("refresh_token", payload["refreshToken"])
        if payload.get("expireIn") is not None:
            normalized.setdefault("expires_in", payload["expireIn"])
        return normalized

    @staticmethod
    def _unwrap_response(payload):
        if isinstance(payload, dict) and isinstance(payload.get("result"), dict):
            result = dict(payload["result"])
            for key, value in payload.items():
                if key != "result" and key not in result:
                    result[key] = value
            return result
        return payload

    @staticmethod
    def _extract_access_token(payload, context):
        token = payload.get("access_token") or payload.get("accessToken")
        if not token:
            raise ValueError(f"DingTalk {context} response does not contain accessToken")
        return token

    @staticmethod
    def _build_access_headers(access_token):
        return {
            "Accept": "application/json",
            "Authorization": f"Bearer {access_token}",
            "x-acs-dingtalk-access-token": access_token,
        }

    @staticmethod
    def _extract_email(user_info):
        for key in (
            "email",
            "orgEmail",
            "org_email",
            "workEmail",
            "work_email",
            "staffEmail",
            "staff_email",
        ):
            value = user_info.get(key)
            if value:
                return str(value).strip().lower()
        return None

    @staticmethod
    def _extract_union_id(user_info):
        union_id = user_info.get("unionId") or user_info.get("unionid") or user_info.get("union_id")
        return str(union_id).strip() if union_id else ""

    @staticmethod
    def _extract_user_id(user_info):
        user_id = user_info.get("userid") or user_info.get("userId")
        return str(user_id).strip() if user_id else ""

    @staticmethod
    def _is_user_active(user_info):
        active = user_info.get("active")
        if active is None:
            active = user_info.get("isActive")
        if active is None:
            return True
        if isinstance(active, bool):
            return active
        value = str(active).strip().lower()
        return value in {"1", "true", "active", "enabled", "normal"}

    def _fetch_missing_user_info(self, user_info):
        union_id = self._extract_union_id(user_info)
        if union_id:
            app_access_token = self.get_app_access_token()
            return self._fetch_contact_user_by_union_id(app_access_token, union_id)
        return {}

    async def _async_fetch_missing_user_info(self, user_info):
        union_id = self._extract_union_id(user_info)
        if union_id:
            app_access_token = await self.async_get_app_access_token()
            return await self._async_fetch_contact_user_by_union_id(app_access_token, union_id)
        return {}

    def _fetch_contact_user_by_union_id(self, access_token, union_id):
        response = sync_request(
            "GET",
            self._build_contact_user_url(union_id),
            headers=self._build_access_headers(access_token),
            timeout=self.http_request_timeout,
        )
        response.raise_for_status()
        return self._unwrap_response(response.json())

    async def _async_fetch_contact_user_by_union_id(self, access_token, union_id):
        response = await async_request(
            "GET",
            self._build_contact_user_url(union_id),
            headers=self._build_access_headers(access_token),
            timeout=self.http_request_timeout,
        )
        response.raise_for_status()
        return self._unwrap_response(response.json())

    def _build_contact_user_url(self, union_id):
        encoded_union_id = urllib.parse.quote(str(union_id), safe="")
        if "{union_id}" in self.contact_user_url:
            return self.contact_user_url.format(union_id=encoded_union_id)
        return f"{self.contact_user_url.rstrip('/')}/{encoded_union_id}"

    def _collect_department_ids(self, access_token):
        queue = deque([self.root_department_id])
        seen = {self.root_department_id}
        department_ids = []

        while queue:
            department_id = queue.popleft()
            department_ids.append(department_id)
            for department in self._list_sub_departments(access_token, department_id):
                child_id = self._extract_department_id(department)
                if child_id is None or child_id in seen:
                    continue
                seen.add(child_id)
                queue.append(child_id)

        return department_ids

    def _list_sub_departments(self, access_token, department_id):
        result = self._call_legacy_oapi(
            self.department_list_url,
            access_token,
            {"dept_id": department_id},
            context=f"list child departments for {department_id}",
        )
        if isinstance(result, list):
            return result
        return result.get("result", []) if isinstance(result, dict) else []

    def _list_department_users(self, access_token, department_id):
        cursor = 0
        while True:
            result = self._call_legacy_oapi(
                self.department_user_list_url,
                access_token,
                {
                    "dept_id": department_id,
                    "cursor": cursor,
                    "size": 100,
                    "language": "zh_CN",
                    "contain_access_limit": False,
                },
                context=f"list users for department {department_id}",
            )

            users = result.get("list") or result.get("user_list") or []
            for user in users:
                yield user

            if not result.get("has_more"):
                break
            next_cursor = result.get("next_cursor")
            if next_cursor is None or next_cursor == cursor:
                break
            cursor = next_cursor

    def _fetch_directory_user_detail(self, access_token, user_stub):
        user_id = self._extract_user_id(user_stub)
        if user_id:
            return self._call_legacy_oapi(
                self.user_detail_url,
                access_token,
                {
                    "userid": user_id,
                    "language": "zh_CN",
                },
                context=f"get detail for user {user_id}",
            )

        union_id = self._extract_union_id(user_stub)
        if union_id:
            return self._fetch_contact_user_by_union_id(access_token, union_id)

        return {}

    def _call_legacy_oapi(self, url, access_token, payload, *, context):
        try:
            with httpx.Client(timeout=self.http_request_timeout) as client:
                response = client.post(
                    url,
                    params={"access_token": access_token},
                    json=payload,
                    headers={"Accept": "application/json"},
                )
                response.raise_for_status()
                data = response.json()
        except Exception as e:
            raise ValueError(f"Failed to {context}: {e}")

        errcode = data.get("errcode")
        if errcode not in (None, 0, "0"):
            errmsg = data.get("errmsg") or "unknown error"
            raise ValueError(f"Failed to {context}: {errmsg} (errcode={errcode})")

        if "result" in data:
            return data["result"]
        return data

    @staticmethod
    def _extract_department_id(department):
        for key in ("dept_id", "deptId", "id"):
            value = department.get(key)
            if value is None:
                continue
            try:
                return int(value)
            except (TypeError, ValueError):
                return None
        return None

    def _user_cache_key(self, user_info):
        user_id = self._extract_user_id(user_info)
        if user_id:
            return f"user:{user_id}"
        union_id = self._extract_union_id(user_info)
        if union_id:
            return f"union:{union_id}"
        return ""
