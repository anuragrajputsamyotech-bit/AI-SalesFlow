import unittest
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import jwt
from pydantic import ValidationError

from app.core.config import Settings, settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_refresh_token,
)

TEST_SECRET_KEY = "test-only-hs256-secret-key-with-at-least-32-bytes-entropy"


class JWTSecurityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.user_id = uuid.uuid4()
        self.session_id = uuid.uuid4()

    def test_create_and_decode_access_token_success(self) -> None:
        frozen_now = datetime.now(timezone.utc).replace(microsecond=0)

        with (
            patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY),
            patch("app.core.security.datetime") as mock_datetime,
        ):
            mock_datetime.now.return_value = frozen_now
            token = create_access_token(self.user_id, self.session_id)
            token_2 = create_access_token(self.user_id, self.session_id)
            payload = decode_access_token(token)
            payload_2 = decode_access_token(token_2)

        self.assertEqual(payload["sub"], str(self.user_id))
        self.assertEqual(payload["sid"], str(self.session_id))
        self.assertEqual(payload["type"], "access")

        parsed_jti = uuid.UUID(payload["jti"])
        self.assertEqual(str(parsed_jti), payload["jti"])
        self.assertEqual(parsed_jti.version, 4)
        self.assertNotEqual(payload["jti"], payload_2["jti"])

        self.assertEqual(payload["iat"], int(frozen_now.timestamp()))
        self.assertEqual(
            payload["exp"],
            int((frozen_now + timedelta(minutes=15)).timestamp()),
        )
        self.assertEqual(payload["exp"] - payload["iat"], 15 * 60)

    def test_missing_required_claim_is_rejected(self) -> None:
        now = datetime.now(timezone.utc).replace(microsecond=0)
        base_claims = {
            "sub": str(self.user_id),
            "sid": str(self.session_id),
            "jti": str(uuid.uuid4()),
            "iat": now,
            "exp": now + timedelta(minutes=15),
            "type": "access",
        }
        for missing_claim in ("sub", "sid", "jti", "iat", "exp", "type"):
            claims = {k: v for k, v in base_claims.items() if k != missing_claim}
            token = jwt.encode(claims, TEST_SECRET_KEY, algorithm="HS256")
            with (
                self.subTest(missing_claim=missing_claim),
                patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY),
            ):
                with self.assertRaises(jwt.InvalidTokenError):
                    decode_access_token(token)

    def test_expired_token_is_rejected(self) -> None:
        past = datetime.now(timezone.utc) - timedelta(minutes=20)
        expired_payload = {
            "sub": str(self.user_id),
            "sid": str(self.session_id),
            "jti": str(uuid.uuid4()),
            "iat": past,
            "exp": past + timedelta(minutes=15),
            "type": "access",
        }
        expired_token = jwt.encode(expired_payload, TEST_SECRET_KEY, algorithm="HS256")

        with patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY):
            with self.assertRaises(jwt.ExpiredSignatureError):
                decode_access_token(expired_token)

    def test_future_issued_token_is_rejected(self) -> None:
        future_iat = datetime.now(timezone.utc) + timedelta(minutes=5)
        future_payload = {
            "sub": str(self.user_id),
            "sid": str(self.session_id),
            "jti": str(uuid.uuid4()),
            "iat": future_iat,
            "exp": future_iat + timedelta(minutes=15),
            "type": "access",
        }
        future_token = jwt.encode(future_payload, TEST_SECRET_KEY, algorithm="HS256")

        with patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY):
            with self.assertRaises(jwt.ImmatureSignatureError):
                decode_access_token(future_token)

    def test_negative_iat_with_valid_future_exp_is_accepted(self) -> None:
        future_exp = datetime.now(timezone.utc) + timedelta(minutes=15)
        payload_in = {
            "sub": str(self.user_id),
            "sid": str(self.session_id),
            "jti": str(uuid.uuid4()),
            "iat": -100,
            "exp": future_exp,
            "type": "access",
        }
        token = jwt.encode(payload_in, TEST_SECRET_KEY, algorithm="HS256")

        with patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY):
            decoded = decode_access_token(token)

        self.assertEqual(decoded["iat"], -100)
        self.assertEqual(decoded["sub"], str(self.user_id))
        self.assertEqual(decoded["sid"], str(self.session_id))

    def test_malformed_numeric_date_claims_are_rejected(self) -> None:
        now = datetime.now(timezone.utc)
        malformed_values = [
            None,
            [],
            {},
            "not-a-timestamp",
            True,
            False,
            float("inf"),
            float("-inf"),
            float("nan"),
            10**20,
            10**400,
        ]

        for claim_name in ("iat", "exp"):
            for bad_value in malformed_values:
                claims = {
                    "sub": str(self.user_id),
                    "sid": str(self.session_id),
                    "jti": str(uuid.uuid4()),
                    "iat": now,
                    "exp": now + timedelta(minutes=15),
                    "type": "access",
                }
                claims[claim_name] = bad_value
                token = jwt.encode(claims, TEST_SECRET_KEY, algorithm="HS256")

                with (
                    self.subTest(claim_name=claim_name, bad_value=bad_value),
                    patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY),
                ):
                    with self.assertRaises(jwt.InvalidTokenError):
                        decode_access_token(token)

    def test_tampered_signature_is_rejected(self) -> None:
        with patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY):
            token = create_access_token(self.user_id, self.session_id)
            header, payload, signature = token.split(".")
            tampered_sig = ("A" if signature[0] != "A" else "B") + signature[1:]
            tampered_token = f"{header}.{payload}.{tampered_sig}"

            with self.assertRaises(jwt.InvalidSignatureError):
                decode_access_token(tampered_token)

    def test_wrong_algorithm_is_rejected(self) -> None:
        now = datetime.now(timezone.utc)
        claims = {
            "sub": str(self.user_id),
            "sid": str(self.session_id),
            "jti": str(uuid.uuid4()),
            "iat": now,
            "exp": now + timedelta(minutes=15),
            "type": "access",
        }
        hs384_token = jwt.encode(claims, TEST_SECRET_KEY, algorithm="HS384")
        none_token = jwt.encode(claims, None, algorithm="none")

        with patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY):
            with self.assertRaises(jwt.InvalidAlgorithmError):
                decode_access_token(hs384_token)
            with self.assertRaises(jwt.InvalidAlgorithmError):
                decode_access_token(none_token)

    def test_wrong_token_type_is_rejected(self) -> None:
        now = datetime.now(timezone.utc)
        claims = {
            "sub": str(self.user_id),
            "sid": str(self.session_id),
            "jti": str(uuid.uuid4()),
            "iat": now,
            "exp": now + timedelta(minutes=15),
            "type": "refresh",
        }
        token = jwt.encode(claims, TEST_SECRET_KEY, algorithm="HS256")

        with patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY):
            with self.assertRaises(jwt.InvalidTokenError):
                decode_access_token(token)

    def test_invalid_uuid_claims_are_rejected(self) -> None:
        now = datetime.now(timezone.utc)
        for bad_claim in ("sub", "sid", "jti"):
            claims = {
                "sub": str(self.user_id),
                "sid": str(self.session_id),
                "jti": str(uuid.uuid4()),
                "iat": now,
                "exp": now + timedelta(minutes=15),
                "type": "access",
            }
            claims[bad_claim] = "not-a-valid-uuid"
            token = jwt.encode(claims, TEST_SECRET_KEY, algorithm="HS256")

            with (
                self.subTest(bad_claim=bad_claim),
                patch.object(settings, "SECRET_KEY", TEST_SECRET_KEY),
            ):
                with self.assertRaises(jwt.InvalidTokenError):
                    decode_access_token(token)

    def test_missing_or_weak_secret_key_is_rejected(self) -> None:
        db_url = "postgresql+psycopg://postgres:pass@localhost:5432/test_db"

        # Settings initialization rejects weak/placeholder secrets and missing production secrets
        with self.assertRaises(ValidationError):
            Settings(DATABASE_URL=db_url, DEBUG=True, SECRET_KEY="too-short")

        with self.assertRaises(ValidationError):
            Settings(
                DATABASE_URL=db_url,
                DEBUG=True,
                SECRET_KEY="change-me-to-a-long-random-secret-key",
            )

        with self.assertRaises(ValidationError):
            Settings(_env_file=None, DATABASE_URL=db_url, DEBUG=False, SECRET_KEY=None)

        # JWT helpers reject missing or weak SECRET_KEY at runtime
        for bad_secret in (None, "", "short-key", "change-me-to-a-long-random-secret-key"):
            with (
                self.subTest(bad_secret=bad_secret),
                patch.object(settings, "SECRET_KEY", bad_secret),
            ):
                with self.assertRaises(ValueError):
                    create_access_token(self.user_id, self.session_id)
                with self.assertRaises(ValueError):
                    decode_access_token("a.b.c")

    def test_env_example_secret_placeholder_is_rejected(self) -> None:
        env_example_path = Path(__file__).resolve().parents[1] / ".env.example"
        secret_line = next(
            line
            for line in env_example_path.read_text(encoding="utf-8").splitlines()
            if line.startswith("SECRET_KEY=")
        )
        example_placeholder = secret_line.split("=", 1)[1].strip()
        db_url = "postgresql+psycopg://postgres:pass@localhost:5432/test_db"

        with self.assertRaises(ValidationError):
            Settings(
                _env_file=None,
                DATABASE_URL=db_url,
                DEBUG=True,
                SECRET_KEY=example_placeholder,
            )

        with patch.object(settings, "SECRET_KEY", example_placeholder):
            with self.assertRaises(ValueError):
                settings.get_jwt_secret_key()
            with self.assertRaises(ValueError):
                create_access_token(self.user_id, self.session_id)
            with self.assertRaises(ValueError):
                decode_access_token("a.b.c")


class RefreshTokenUtilityTests(unittest.TestCase):
    def test_generate_refresh_token_is_random_and_high_entropy(self) -> None:
        tokens = {generate_refresh_token() for _ in range(20)}

        self.assertEqual(len(tokens), 20)
        for token in tokens:
            self.assertIsInstance(token, str)
            self.assertGreaterEqual(len(token), 64)

    def test_hash_refresh_token_is_deterministic_sha256_hex(self) -> None:
        token = generate_refresh_token()
        digest_1 = hash_refresh_token(token)
        digest_2 = hash_refresh_token(token)

        self.assertEqual(digest_1, digest_2)
        self.assertEqual(len(digest_1), 64)
        self.assertTrue(all(ch in "0123456789abcdef" for ch in digest_1))

    def test_different_refresh_tokens_produce_different_hashes(self) -> None:
        token_a = generate_refresh_token()
        token_b = generate_refresh_token()

        self.assertNotEqual(token_a, token_b)
        self.assertNotEqual(hash_refresh_token(token_a), hash_refresh_token(token_b))

    def test_hash_refresh_token_rejects_empty_or_non_string(self) -> None:
        with self.assertRaises(ValueError):
            hash_refresh_token("")
        with self.assertRaises(TypeError):
            hash_refresh_token(None)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
