import json
import unittest
import uuid
from datetime import datetime, timezone
from unittest.mock import patch

from pydantic import ValidationError

from app.core.config import settings
from app.modules.auth.schemas import (
    LoginRequest,
    RefreshTokenRequest,
    TokenResponse,
    UserResponse,
)
from app.modules.users.models import User, UserRole


class LoginRequestTests(unittest.TestCase):
    def test_valid_login_request(self) -> None:
        payload = LoginRequest(
            email="sales.exec@aisalesflow.local",
            password="CorrectHorseBatteryStaple!",
        )
        self.assertEqual(payload.email, "sales.exec@aisalesflow.local")
        self.assertEqual(
            payload.password.get_secret_value(),
            "CorrectHorseBatteryStaple!",
        )

    def test_email_is_stripped_and_lowercased(self) -> None:
        payload = LoginRequest(
            email="  Sales.Manager+CRM@AiSalesFlow.COM  ",
            password="valid-password",
        )
        self.assertEqual(payload.email, "sales.manager+crm@aisalesflow.com")

    def test_invalid_email_is_rejected(self) -> None:
        invalid_emails = [
            "not-an-email",
            "@aisalesflow.com",
            "user@",
            "user@localhost",
            "user name@aisalesflow.com",
            "user..name@aisalesflow.com",
            ".user@aisalesflow.com",
            "user.@aisalesflow.com",
            "user@.aisalesflow.com",
            "user@aisalesflow..com",
            "user@-aisalesflow.com",
            f"{'a' * 65}@aisalesflow.com",
            f"{'a' * 245}@example.com",
        ]
        for bad_email in invalid_emails:
            with self.subTest(bad_email=bad_email):
                with self.assertRaises(ValidationError):
                    LoginRequest(email=bad_email, password="valid-password")

    def test_empty_email_is_rejected(self) -> None:
        for empty_email in ("", "   ", "\t\n"):
            with self.subTest(empty_email=repr(empty_email)):
                with self.assertRaises(ValidationError):
                    LoginRequest(email=empty_email, password="valid-password")

    def test_empty_password_is_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            LoginRequest(email="user@aisalesflow.com", password="")

    def test_password_whitespace_is_preserved(self) -> None:
        raw_password = "  leading and trailing spaces\t "
        payload = LoginRequest(
            email="user@aisalesflow.com",
            password=raw_password,
        )
        self.assertEqual(payload.password.get_secret_value(), raw_password)

    def test_password_is_not_exposed_in_repr_or_str(self) -> None:
        secret_value = "SuperSecretPlaintext123!"
        payload = LoginRequest(
            email="user@aisalesflow.com",
            password=secret_value,
        )
        self.assertNotIn(secret_value, repr(payload))
        self.assertNotIn(secret_value, str(payload))
        self.assertIn("**********", repr(payload))


class TokenResponseTests(unittest.TestCase):
    def test_token_response_serialization_and_default_lifetime(self) -> None:
        response = TokenResponse(
            access_token="header.payload.signature",
            refresh_token="opaque-refresh-token-value",
        )
        dumped = response.model_dump()
        self.assertEqual(
            dumped,
            {
                "access_token": "header.payload.signature",
                "refresh_token": "opaque-refresh-token-value",
                "token_type": "bearer",
                "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            },
        )
        self.assertNotIn("password", dumped)
        self.assertNotIn("refresh_token_hash", dumped)
        self.assertNotIn("header.payload.signature", repr(response))
        self.assertNotIn("opaque-refresh-token-value", repr(response))

        parsed_json = json.loads(response.model_dump_json())
        self.assertEqual(parsed_json, dumped)

    def test_expires_in_uses_access_token_expire_minutes_setting(self) -> None:
        with patch.object(settings, "ACCESS_TOKEN_EXPIRE_MINUTES", 20):
            response = TokenResponse(
                access_token="abc",
                refresh_token="def",
            )
        self.assertEqual(response.expires_in, 20 * 60)

    def test_token_type_validation(self) -> None:
        valid = TokenResponse(
            access_token="abc",
            refresh_token="def",
            token_type="bearer",
        )
        self.assertEqual(valid.token_type, "bearer")

        for bad_type in ("Bearer", "mac", "token", ""):
            with self.subTest(bad_type=bad_type):
                with self.assertRaises(ValidationError):
                    TokenResponse(
                        access_token="abc",
                        refresh_token="def",
                        token_type=bad_type,  # type: ignore[arg-type]
                    )


class UserResponseTests(unittest.TestCase):
    def test_user_response_from_sqlalchemy_user_and_hides_password_hash(self) -> None:
        user_id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        orm_user = User(
            id=user_id,
            full_name="Anurag Rajput",
            email="anurag@aisalesflow.local",
            password_hash="$argon2id$v=19$m=65536,t=3,p=4$sensitivehashvalue",
            role=UserRole.ADMIN,
            is_active=True,
            created_at=now,
            updated_at=now,
        )

        schema_user = UserResponse.model_validate(orm_user)
        dumped = schema_user.model_dump()
        self.assertEqual(
            dumped,
            {
                "id": user_id,
                "full_name": "Anurag Rajput",
                "email": "anurag@aisalesflow.local",
                "role": UserRole.ADMIN,
            },
        )
        self.assertNotIn("password_hash", dumped)
        self.assertNotIn("is_active", dumped)

        json_payload = schema_user.model_dump_json()
        self.assertNotIn("sensitivehashvalue", json_payload)
        self.assertEqual(json.loads(json_payload)["role"], "admin")


class RefreshTokenRequestTests(unittest.TestCase):
    def test_valid_refresh_token_request_and_masked_repr(self) -> None:
        raw_token = "opaque-refresh-token-abc-123"
        payload = RefreshTokenRequest(refresh_token=raw_token)
        self.assertEqual(payload.refresh_token.get_secret_value(), raw_token)
        self.assertNotIn(raw_token, repr(payload))
        self.assertNotIn(raw_token, str(payload))
        self.assertIn("**********", repr(payload))

    def test_blank_refresh_token_is_rejected(self) -> None:
        for blank in ("", "   ", "\t\n"):
            with self.subTest(blank=repr(blank)):
                with self.assertRaises(ValidationError):
                    RefreshTokenRequest(refresh_token=blank)


if __name__ == "__main__":
    unittest.main()
