"""PIN de acesso (guardado apenas como hash PBKDF2)."""
import hashlib
import hmac
import os

ITERACOES = 200_000


def gerar_hash(pin: str) -> str:
    sal = os.urandom(16)
    h = hashlib.pbkdf2_hmac("sha256", pin.encode(), sal, ITERACOES)
    return f"{ITERACOES}${sal.hex()}${h.hex()}"


def conferir(pin: str, guardado: str) -> bool:
    try:
        it, sal, h = guardado.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(sal), int(it))
        return hmac.compare_digest(calc.hex(), h)
    except (ValueError, AttributeError):
        return False


def pin_valido(pin: str) -> bool:
    return pin.isdigit() and 4 <= len(pin) <= 8
