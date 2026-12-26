# Sends notifications to phones and computers, encrypted so only their browser can read them
# https://www.rfc-editor.org/rfc/rfc8291 and https://www.rfc-editor.org/rfc/rfc8292
import http.client
import json
import os
import time
from base64 import urlsafe_b64decode, urlsafe_b64encode
from contextlib import closing
from functools import lru_cache
from hashlib import sha256
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from database import connect
from routes import USER_AGENT
from settings import get_setting

# Google (also Brave, Opera and Samsung), Apple, Firefox and Edge
HOSTS = ("fcm.googleapis.com",)
HOST_ENDINGS = (".push.apple.com", ".push.services.mozilla.com", ".notify.windows.com")

TOKEN_LASTS = 12 * 60 * 60  # Seconds. 24 hours is the most allowed
NEW_TOKEN = 6 * 60 * 60  # Apple blocks new ones more than once an hour

tokens = {}  # origin: (time made, token)


# Turned off in the browser, or the app was removed
class DeviceGone(Exception):
    pass


class PushError(Exception):
    def __init__(self, problem: str, try_again: bool):
        super().__init__(problem)
        self.try_again = try_again


def create_table():
    with closing(connect()) as db, db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS pushKey (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                pem TEXT NOT NULL
            )
            """
        )


create_table()


def to_text(data: bytes) -> str:
    return urlsafe_b64encode(data).rstrip(b"=").decode()


def to_bytes(text: str) -> bytes:
    return urlsafe_b64decode(text + "=" * (-len(text) % 4))


def is_push_address(address: str) -> bool:
    try:
        parts = urlsplit(address)
        host, port = parts.hostname or "", parts.port
    except ValueError:
        return False
    return (
        parts.scheme == "https"
        and port in (None, 443)
        and parts.username is None
        and address.isascii()
        and address.isprintable()
        and " " not in address
        and (host in HOSTS or host.endswith(HOST_ENDINGS))
    )


# Raises ValueError if it isn't a real key
def read_public_key(text: str) -> ec.EllipticCurvePublicKey:
    return ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), to_bytes(text))


def write_public_key(key: ec.EllipticCurvePrivateKey) -> bytes:
    return key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )


# Proves notifications come from this app. Made once, then kept in the database
@lru_cache
def get_key() -> ec.EllipticCurvePrivateKey:
    new = ec.generate_private_key(ec.SECP256R1()).private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    with closing(connect()) as db, db:
        db.execute("INSERT OR IGNORE INTO pushKey (id, pem) VALUES (1, ?)", (new.decode(),))
        pem = db.execute("SELECT pem FROM pushKey").fetchone()["pem"]
    return serialization.load_pem_private_key(pem.encode(), password=None)


def get_public_key() -> str:
    return to_text(write_public_key(get_key()))


def get_token(origin: str) -> str:
    now = int(time.time())
    made, token = tokens.get(origin, (0, ""))
    if now - made < NEW_TOKEN:
        return token

    claims = {"aud": origin, "exp": now + TOKEN_LASTS}
    contact = get_setting("CONTACT_URL")  # Apple needs this
    if contact:
        claims["sub"] = contact
    parts = ({"typ": "JWT", "alg": "ES256"}, claims)
    text = ".".join(to_text(json.dumps(part).encode()) for part in parts)
    signature = get_key().sign(text.encode(), ec.ECDSA(hashes.SHA256()))
    numbers = decode_dss_signature(signature)
    token = f"{text}.{to_text(b''.join(number.to_bytes(32, 'big') for number in numbers))}"
    tokens[origin] = (now, token)
    return token


def derive(secret: bytes, salt: bytes, info: bytes, length: int) -> bytes:
    return HKDF(hashes.SHA256(), length, salt, info).derive(secret)


def encrypt(message: bytes, browser_key: str, auth: str) -> bytes:
    key = ec.generate_private_key(ec.SECP256R1())  # New for every message
    salt = os.urandom(16)
    public = write_public_key(key)

    shared = key.exchange(ec.ECDH(), read_public_key(browser_key))
    info = b"WebPush: info\0" + to_bytes(browser_key) + public
    secret = derive(shared, to_bytes(auth), info, 32)
    message_key = derive(secret, salt, b"Content-Encoding: aes128gcm\0", 16)
    nonce = derive(secret, salt, b"Content-Encoding: nonce\0", 12)

    header = salt + (4096).to_bytes(4, "big") + bytes([len(public)]) + public
    return header + AESGCM(message_key).encrypt(nonce, message + b"\x02", None)


# A newer message with the same tag replaces one that hasn't arrived yet.
# keep_for is how many seconds to keep trying if the phone is off
def send(endpoint: str, browser_key: str, auth: str, message: dict, tag: str, keep_for: int):
    origin = f"https://{urlsplit(endpoint).hostname}"
    request = Request(
        endpoint,
        data=encrypt(json.dumps(message, ensure_ascii=False).encode(), browser_key, auth),
        headers={
            "Authorization": f"vapid t={get_token(origin)}, k={get_public_key()}",
            "Content-Encoding": "aes128gcm",
            "Content-Type": "application/octet-stream",
            "TTL": str(keep_for),
            "Topic": to_text(sha256(tag.encode()).digest())[:32],
            "Urgency": "high",
            "User-Agent": USER_AGENT,
        },
    )
    try:
        with urlopen(request, timeout=10):
            pass
    except HTTPError as error:
        if error.code in (404, 410):
            raise DeviceGone
        raise PushError(f"{origin} said {error.code}", error.code == 429 or error.code >= 500)
    except (OSError, http.client.HTTPException) as error:
        raise PushError(f"Couldn't reach {origin}: {error}", True)
