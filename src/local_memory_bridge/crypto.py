import hashlib
import hmac
import json
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from .errors import VaultError


class Cipher:
    def __init__(self, secret: bytes):
        if not isinstance(secret, bytes) or len(secret) != 32:
            raise VaultError("invalid_key")
        keys = HKDF(algorithm=hashes.SHA256(), length=64, salt=None, info=b"lmb-v1/keys").derive(secret)
        self.aes = AESGCM(keys[:32])
        self.index_key = keys[32:]

    def digest(self, domain: str, value: str) -> bytes:
        return hmac.digest(self.index_key, domain.encode() + b"\0" + value.encode(), hashlib.sha256)

    def seal(self, payload, aad: bytes) -> bytes:
        nonce = os.urandom(12)
        data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
        return nonce + self.aes.encrypt(nonce, data, aad)

    def open(self, blob: bytes, aad: bytes):
        try:
            return json.loads(self.aes.decrypt(blob[:12], blob[12:], aad))
        except (InvalidTag, ValueError, TypeError, UnicodeError) as exc:
            raise VaultError("authentication_failed") from exc


def password_pack(data: bytes, password: str) -> bytes:
    if len(password) < 12:
        raise VaultError("backup_password_minimum_12_characters")
    salt, nonce = os.urandom(16), os.urandom(12)
    key = Scrypt(salt=salt, length=32, n=2**17, r=8, p=1).derive(password.encode())
    header = b"LMB1" + salt + nonce
    return header + AESGCM(key).encrypt(nonce, data, header)


def password_unpack(data: bytes, password: str) -> bytes:
    if not data.startswith(b"LMB1") or len(data) < 48 or len(data) > 512 * 1024 * 1024:
        raise VaultError("invalid_backup")
    try:
        key = Scrypt(salt=data[4:20], length=32, n=2**17, r=8, p=1).derive(password.encode())
        return AESGCM(key).decrypt(data[20:32], data[32:], data[:32])
    except (InvalidTag, ValueError) as exc:
        raise VaultError("backup_authentication_failed") from exc
