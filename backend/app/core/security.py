import base64
import hashlib
import hmac
from typing import Optional
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


class FieldCipher:
    """Criptografia em nível de aplicação para campos sensíveis (LGPD)."""

    def __init__(self, key: Optional[str] = None, pepper: Optional[str] = None) -> None:
        settings = get_settings()
        raw_key = key or settings.FIELD_ENCRYPTION_KEY
        if not raw_key:
            # Chave determinística apenas para ambiente local sem .env configurado;
            # em produção FIELD_ENCRYPTION_KEY é obrigatória via KMS/env.
            digest = hashlib.sha256(b"alento-local-dev-key").digest()
            raw_key = base64.urlsafe_b64encode(digest).decode("ascii")
        self._fernet = Fernet(raw_key.encode("ascii") if isinstance(raw_key, str) else raw_key)
        self._pepper = (pepper or settings.HASH_PEPPER).encode("utf-8")

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt(self, ciphertext: str) -> str:
        try:
            return self._fernet.decrypt(ciphertext.encode("ascii")).decode("utf-8")
        except InvalidToken as exc:
            raise ValueError("Falha ao decifrar campo sensível.") from exc

    def blind_index(self, value: str) -> str:
        """Hash HMAC-SHA256 para busca exata sem armazenar o dado em claro."""
        normalized = value.strip().lower().encode("utf-8")
        return hmac.new(self._pepper, normalized, hashlib.sha256).hexdigest()


def mask_cpf(cpf: str) -> str:
    digits = "".join(ch for ch in cpf if ch.isdigit())
    if len(digits) != 11:
        return "***.***.***-**"
    return f"***.{digits[3:6]}.{digits[6:9]}-**"


def mask_email(email: str) -> str:
    if "@" not in email:
        return "***"
    local, domain = email.split("@", 1)
    prefix = local[:2] if len(local) >= 2 else local[:1]
    return f"{prefix}***@{domain}"


def mask_phone(phone: str) -> str:
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) < 4:
        return "****"
    return f"***-**{digits[-4:]}"
