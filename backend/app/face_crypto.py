from secrets import token_bytes

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


MAGIC = b"CCF1"
NONCE_BYTES = 12
OVERHEAD = len(MAGIC) + NONCE_BYTES + 16


class FaceCipher:
    def __init__(self, key_hex: str):
        try:
            key = bytes.fromhex(key_hex)
        except ValueError:
            raise RuntimeError("FACE_DATA_KEY must contain 64 hexadecimal characters.") from None
        if len(key_hex) != 64 or len(key) != 32:
            raise RuntimeError("FACE_DATA_KEY must contain 64 hexadecimal characters.")
        self.aes = AESGCM(key)

    def _encrypt(self, data: bytes, context: bytes) -> bytes:
        nonce = token_bytes(NONCE_BYTES)
        return MAGIC + nonce + self.aes.encrypt(nonce, data, MAGIC + context)

    def _decrypt(self, stored: bytes, context: bytes) -> bytes:
        if not stored.startswith(MAGIC) or len(stored) < OVERHEAD:
            raise ValueError("Invalid encrypted face data")
        end = len(MAGIC) + NONCE_BYTES
        return self.aes.decrypt(stored[len(MAGIC):end], stored[end:], MAGIC + context)

    def encrypt_photo(self, data: bytes, student_id: int, storage_name: str) -> bytes:
        return self._encrypt(data, f"photo:{student_id}:{storage_name}".encode("ascii"))

    def decrypt_photo(self, data: bytes, student_id: int, storage_name: str) -> bytes:
        return self._decrypt(data, f"photo:{student_id}:{storage_name}".encode("ascii"))

    def encrypt_embedding(self, packed_vector: bytes, student_id: int, model_version: str) -> bytes:
        return self._encrypt(packed_vector, f"embedding:{student_id}:{model_version}".encode("utf-8"))

    def decrypt_embedding(self, stored: bytes, student_id: int, model_version: str) -> bytes:
        return self._decrypt(stored, f"embedding:{student_id}:{model_version}".encode("utf-8"))
