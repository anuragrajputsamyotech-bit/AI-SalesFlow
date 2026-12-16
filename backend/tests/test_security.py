import unittest

from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.security import (
    MAX_PASSWORD_LENGTH,
    hash_password,
    verify_and_update_password,
    verify_password,
)


class PasswordSecurityTests(unittest.TestCase):
    def test_hash_password_produces_argon2id_phc_string(self) -> None:
        password = "StrongPassword#2026"
        hashed = hash_password(password)

        self.assertIsInstance(hashed, str)
        self.assertTrue(hashed.startswith("$argon2id$"))
        self.assertLessEqual(len(hashed), 255)
        self.assertNotIn(password, hashed)

    def test_verify_password_accepts_correct_password(self) -> None:
        password = "CorrectHorseBatteryStaple"
        hashed = hash_password(password)

        self.assertTrue(verify_password(password, hashed))

    def test_verify_password_rejects_incorrect_password(self) -> None:
        hashed = hash_password("OriginalSecret1!")

        self.assertFalse(verify_password("WrongSecret1!", hashed))
        self.assertEqual(verify_and_update_password("WrongSecret1!", hashed), (False, None))

    def test_different_passwords_produce_different_hashes(self) -> None:
        hash_a = hash_password("FirstPassword1!")
        hash_b = hash_password("SecondPassword2!")

        self.assertNotEqual(hash_a, hash_b)

    def test_same_password_produces_different_salted_hashes(self) -> None:
        password = "SamePassword123!"
        hash_1 = hash_password(password)
        hash_2 = hash_password(password)

        self.assertNotEqual(hash_1, hash_2)
        self.assertTrue(verify_password(password, hash_1))
        self.assertTrue(verify_password(password, hash_2))

    def test_empty_password_is_rejected(self) -> None:
        valid_hash = hash_password("ValidPassword1!")

        with self.assertRaises(ValueError):
            hash_password("")

        self.assertFalse(verify_password("", valid_hash))
        self.assertEqual(verify_and_update_password("", valid_hash), (False, None))

    def test_password_exceeding_max_length_is_rejected(self) -> None:
        max_len_password = "a" * MAX_PASSWORD_LENGTH
        too_long_password = "a" * (MAX_PASSWORD_LENGTH + 1)

        hashed_max = hash_password(max_len_password)
        self.assertTrue(verify_password(max_len_password, hashed_max))

        with self.assertRaises(ValueError):
            hash_password(too_long_password)

        self.assertFalse(verify_password(too_long_password, hashed_max))
        self.assertEqual(
            verify_and_update_password(too_long_password, hashed_max),
            (False, None),
        )

    def test_malformed_or_unknown_hash_returns_false_safely(self) -> None:
        malformed_hashes = [
            "",
            "plain-text-not-a-hash",
            "$bcrypt$2b$12$invalid",
            "$argon2id$v=19$m=65536,t=3,p=4",
        ]
        for bad_hash in malformed_hashes:
            with self.subTest(bad_hash=bad_hash):
                self.assertFalse(verify_password("AnyPassword1!", bad_hash))
                self.assertEqual(
                    verify_and_update_password("AnyPassword1!", bad_hash),
                    (False, None),
                )

    def test_non_string_inputs_raise_type_error(self) -> None:
        valid_hash = hash_password("ValidPassword1!")

        with self.assertRaises(TypeError):
            hash_password(None)  # type: ignore[arg-type]

        with self.assertRaises(TypeError):
            verify_password(None, valid_hash)  # type: ignore[arg-type]

        with self.assertRaises(TypeError):
            verify_and_update_password("ValidPassword1!", None)  # type: ignore[arg-type]

    def test_verify_and_update_rehashes_when_parameters_are_weaker(self) -> None:
        password = "UpgradeMyHash123!"
        weaker_hasher = PasswordHash(
            (Argon2Hasher(time_cost=1, memory_cost=16384, parallelism=1),)
        )
        old_hash = weaker_hasher.hash(password)

        is_valid, updated_hash = verify_and_update_password(password, old_hash)

        self.assertTrue(is_valid)
        self.assertIsNotNone(updated_hash)
        self.assertNotEqual(updated_hash, old_hash)
        assert updated_hash is not None
        self.assertTrue(updated_hash.startswith("$argon2id$"))
        self.assertEqual(verify_and_update_password(password, updated_hash), (True, None))

    def test_verify_and_update_does_not_rehash_current_parameters(self) -> None:
        password = "CurrentParamsPassword1!"
        current_hash = hash_password(password)

        is_valid, updated_hash = verify_and_update_password(password, current_hash)

        self.assertTrue(is_valid)
        self.assertIsNone(updated_hash)


if __name__ == "__main__":
    unittest.main()
