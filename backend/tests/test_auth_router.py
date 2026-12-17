import asyncio
import json
import unittest
import uuid
from unittest.mock import patch

from fastapi import status

from app.core.config import settings
from app.db.database import get_db
from app.main import app
from app.modules.auth.schemas import TokenResponse
from app.modules.auth.service import InvalidCredentialsError, InvalidRefreshTokenError
from app.modules.users.models import User, UserRole


async def _call_asgi(
    method: str,
    path: str,
    *,
    json_body: dict[str, object] | None = None,
    headers: dict[str, str] | None = None,
    client: tuple[str, int] | None = ("127.0.0.1", 12345),
) -> tuple[int, dict[str, str], dict[str, object]]:
    body_bytes = (
        json.dumps(json_body).encode("utf-8") if json_body is not None else b""
    )
    request_headers: list[tuple[bytes, bytes]] = []
    if json_body is not None:
        request_headers.append((b"content-type", b"application/json"))
        request_headers.append((b"content-length", str(len(body_bytes)).encode("ascii")))
    for key, value in (headers or {}).items():
        request_headers.append(
            (key.lower().encode("latin-1"), value.encode("latin-1"))
        )

    scope: dict[str, object] = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": request_headers,
        "client": client,
        "server": ("testserver", 80),
    }

    sent_request = False

    async def receive() -> dict[str, object]:
        nonlocal sent_request
        if not sent_request:
            sent_request = True
            return {"type": "http.request", "body": body_bytes, "more_body": False}
        return {"type": "http.disconnect"}

    response_status = 500
    response_headers: dict[str, str] = {}
    body_chunks: list[bytes] = []

    async def send(message: dict[str, object]) -> None:
        nonlocal response_status, response_headers
        if message["type"] == "http.response.start":
            response_status = int(message["status"])
            response_headers = {
                k.decode("latin-1").lower(): v.decode("latin-1")
                for k, v in message.get("headers", [])
            }
        elif message["type"] == "http.response.body":
            body_chunks.append(bytes(message.get("body", b"")))

    await app(scope, receive, send)
    raw_body = b"".join(body_chunks)
    parsed_body = json.loads(raw_body.decode("utf-8")) if raw_body else {}
    return response_status, response_headers, parsed_body


class AuthRouterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fake_db = object()

        def _override_get_db():
            yield self.fake_db

        app.dependency_overrides[get_db] = _override_get_db
        self.addCleanup(app.dependency_overrides.clear)

        self.user_id = uuid.uuid4()
        self.user = User(
            id=self.user_id,
            full_name="Sales Executive",
            email="sales.exec@aisalesflow.local",
            password_hash="$argon2id$sensitive-hash-must-never-leak",
            role=UserRole.SALES_EXECUTIVE,
            is_active=True,
        )
        self.token_response = TokenResponse(
            access_token="jwt-access-token-value",
            refresh_token="opaque-refresh-token-value",
            token_type="bearer",
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )

    def test_login_success_returns_200_tokens_and_public_user(self) -> None:
        with patch(
            "app.modules.auth.router.login_user",
            return_value=(self.user, self.token_response),
        ) as mock_login:
            status_code, _, body = asyncio.run(
                _call_asgi(
                    "POST",
                    "/api/v1/auth/login",
                    json_body={
                        "email": "Sales.Exec@AiSalesFlow.local",
                        "password": "StrongPassword!2026",
                    },
                    headers={"User-Agent": "AI-SalesFlow-Client/1.0"},
                    client=("203.0.113.10", 54321),
                )
            )

        self.assertEqual(status_code, status.HTTP_200_OK)
        self.assertEqual(
            body,
            {
                "access_token": "jwt-access-token-value",
                "refresh_token": "opaque-refresh-token-value",
                "token_type": "bearer",
                "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
                "user": {
                    "id": str(self.user_id),
                    "full_name": "Sales Executive",
                    "email": "sales.exec@aisalesflow.local",
                    "role": "sales_executive",
                },
            },
        )
        self.assertNotIn("password_hash", json.dumps(body))
        self.assertNotIn("refresh_token_hash", json.dumps(body))
        self.assertNotIn("is_active", body["user"])
        mock_login.assert_called_once()

    def test_invalid_credentials_cases_return_identical_401_response(self) -> None:
        cases = [
            ("unknown_email", "unknown@aisalesflow.local"),
            ("incorrect_password", "sales.exec@aisalesflow.local"),
            ("inactive_account", "disabled@aisalesflow.local"),
        ]
        responses: list[tuple[int, dict[str, object]]] = []

        for case_name, email in cases:
            with (
                self.subTest(case=case_name),
                patch(
                    "app.modules.auth.router.login_user",
                    side_effect=InvalidCredentialsError("Invalid email or password."),
                ),
            ):
                status_code, _, body = asyncio.run(
                    _call_asgi(
                        "POST",
                        "/api/v1/auth/login",
                        json_body={
                            "email": email,
                            "password": "WrongOrAnyPassword!1",
                        },
                    )
                )
                responses.append((status_code, body))
                self.assertEqual(status_code, status.HTTP_401_UNAUTHORIZED)
                self.assertEqual(body, {"detail": "Invalid email or password."})

        self.assertTrue(all(resp == responses[0] for resp in responses))

    def test_user_agent_and_client_ip_are_forwarded_and_x_forwarded_for_ignored(
        self,
    ) -> None:
        with patch(
            "app.modules.auth.router.login_user",
            return_value=(self.user, self.token_response),
        ) as mock_login:
            status_code, _, _ = asyncio.run(
                _call_asgi(
                    "POST",
                    "/api/v1/auth/login",
                    json_body={
                        "email": "sales.exec@aisalesflow.local",
                        "password": "StrongPassword!2026",
                    },
                    headers={
                        "User-Agent": "CustomBrowser/9.0",
                        "X-Forwarded-For": "198.51.100.99",
                    },
                    client=("10.20.30.40", 40000),
                )
            )

        self.assertEqual(status_code, status.HTTP_200_OK)
        call_kwargs = mock_login.call_args.kwargs
        self.assertIs(call_kwargs["db"], self.fake_db)
        self.assertEqual(call_kwargs["user_agent"], "CustomBrowser/9.0")
        self.assertEqual(call_kwargs["ip_address"], "10.20.30.40")

    def test_missing_request_client_passes_none_ip_safely(self) -> None:
        with patch(
            "app.modules.auth.router.login_user",
            return_value=(self.user, self.token_response),
        ) as mock_login:
            status_code, _, _ = asyncio.run(
                _call_asgi(
                    "POST",
                    "/api/v1/auth/login",
                    json_body={
                        "email": "sales.exec@aisalesflow.local",
                        "password": "StrongPassword!2026",
                    },
                    client=None,
                )
            )

        self.assertEqual(status_code, status.HTTP_200_OK)
        self.assertIsNone(mock_login.call_args.kwargs["ip_address"])
        self.assertIsNone(mock_login.call_args.kwargs["user_agent"])

    def test_unexpected_server_error_is_not_masked_as_401(self) -> None:
        with patch(
            "app.modules.auth.router.login_user",
            side_effect=RuntimeError("unexpected db outage"),
        ):
            with self.assertRaises(RuntimeError):
                asyncio.run(
                    _call_asgi(
                        "POST",
                        "/api/v1/auth/login",
                        json_body={
                            "email": "sales.exec@aisalesflow.local",
                            "password": "StrongPassword!2026",
                        },
                    )
                )

    def test_health_routes_and_openapi_schema_remain_registered(self) -> None:
        route_methods = {
            (route.path, tuple(sorted(route.methods or ())))
            for route in app.routes
            if hasattr(route, "path") and hasattr(route, "methods")
        }
        self.assertIn(("/health", ("GET",)), route_methods)
        self.assertIn(("/health/db", ("GET",)), route_methods)
        self.assertEqual(app.url_path_for("login"), "/api/v1/auth/login")

        status_code, _, health_body = asyncio.run(_call_asgi("GET", "/health"))
        self.assertEqual(status_code, status.HTTP_200_OK)
        self.assertEqual(
            health_body,
            {"status": "healthy", "application": settings.APP_NAME},
        )

        openapi_schema = app.openapi()
        self.assertIn("/health", openapi_schema["paths"])
        self.assertIn("get", openapi_schema["paths"]["/health"])
        self.assertIn("/health/db", openapi_schema["paths"])
        self.assertIn("get", openapi_schema["paths"]["/health/db"])
        self.assertIn("/api/v1/auth/login", openapi_schema["paths"])
        self.assertIn("post", openapi_schema["paths"]["/api/v1/auth/login"])

        login_op = openapi_schema["paths"]["/api/v1/auth/login"]["post"]
        self.assertIn("requestBody", login_op)
        self.assertIn("200", login_op["responses"])

        schemas = openapi_schema["components"]["schemas"]
        self.assertIn("LoginRequest", schemas)
        self.assertIn("LoginResponse", schemas)
        self.assertIn("RefreshTokenRequest", schemas)
        self.assertIn("TokenResponse", schemas)
        self.assertIn("UserResponse", schemas)
        self.assertNotIn("password_hash", schemas["UserResponse"]["properties"])

        self.assertEqual(app.url_path_for("refresh"), "/api/v1/auth/refresh")
        self.assertIn("/api/v1/auth/refresh", openapi_schema["paths"])
        self.assertIn("post", openapi_schema["paths"]["/api/v1/auth/refresh"])

    def test_refresh_success_returns_200_token_response_and_forwards_metadata(
        self,
    ) -> None:
        with patch(
            "app.modules.auth.router.refresh_user_session",
            return_value=self.token_response,
        ) as mock_refresh:
            status_code, _, body = asyncio.run(
                _call_asgi(
                    "POST",
                    "/api/v1/auth/refresh",
                    json_body={"refresh_token": "opaque-refresh-token-input"},
                    headers={
                        "User-Agent": "AI-SalesFlow-Client/2.0",
                        "X-Forwarded-For": "198.51.100.42",
                    },
                    client=("10.10.10.25", 55555),
                )
            )

        self.assertEqual(status_code, status.HTTP_200_OK)
        self.assertEqual(
            body,
            {
                "access_token": "jwt-access-token-value",
                "refresh_token": "opaque-refresh-token-value",
                "token_type": "bearer",
                "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            },
        )
        call_kwargs = mock_refresh.call_args.kwargs
        self.assertIs(call_kwargs["db"], self.fake_db)
        self.assertEqual(
            call_kwargs["refresh_data"].refresh_token.get_secret_value(),
            "opaque-refresh-token-input",
        )
        self.assertEqual(call_kwargs["user_agent"], "AI-SalesFlow-Client/2.0")
        self.assertEqual(call_kwargs["ip_address"], "10.10.10.25")

    def test_refresh_invalid_token_returns_generic_401(self) -> None:
        with patch(
            "app.modules.auth.router.refresh_user_session",
            side_effect=InvalidRefreshTokenError("Invalid or expired refresh token."),
        ):
            status_code, _, body = asyncio.run(
                _call_asgi(
                    "POST",
                    "/api/v1/auth/refresh",
                    json_body={"refresh_token": "bad-or-reused-token"},
                )
            )

        self.assertEqual(status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(body, {"detail": "Invalid or expired refresh token."})

    def test_refresh_blank_token_returns_422(self) -> None:
        status_code, _, _ = asyncio.run(
            _call_asgi(
                "POST",
                "/api/v1/auth/refresh",
                json_body={"refresh_token": "   "},
            )
        )
        self.assertEqual(status_code, status.HTTP_422_UNPROCESSABLE_CONTENT)


if __name__ == "__main__":
    unittest.main()
