"""Explicit local owner-secret provisioning. Never return the secret in status."""
import csv
import os
import re
import secrets
import subprocess
from io import StringIO
from pathlib import Path


def operator_token_path():
    configured = os.getenv("PYON_OPERATOR_TOKEN_FILE")
    return Path(configured) if configured else Path(os.getenv("LOCALAPPDATA", str(Path.home()/".local"/"share")))/"PyonTrading2"/"operator-token.txt"


def load_operator_token(path=None, *, environment_token=None):
    explicit = os.getenv("PYON_OPERATOR_TOKEN", "") if environment_token is None else environment_token
    if explicit.strip():
        return explicit.strip()
    target = Path(path) if path else operator_token_path()
    try:
        if target.is_symlink() or target.stat().st_size > 256:
            return None
        value = target.read_text(encoding="ascii").strip()
        return value if re.fullmatch(r"[A-Za-z0-9_-]{43,128}", value) else None
    except (OSError, UnicodeError):
        return None


def provision_operator_token(path=None):
    target = Path(path) if path else operator_token_path()
    if target.exists():
        if not load_operator_token(target, environment_token=""):
            raise ValueError("EXISTING_OPERATOR_FILE_REQUIRES_OWNER_REPAIR_NOT_OVERWRITTEN")
        return {"created": False, "path": str(target.resolve())}
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        if os.name == "nt":
            result = subprocess.run(["whoami", "/user", "/fo", "csv", "/nh"], capture_output=True, text=True, check=True, timeout=10)
            sid = next((field for row in csv.reader(StringIO(result.stdout)) for field in row if re.fullmatch(r"S-1-[0-9-]+", field)), None)
            if not sid:
                raise ValueError("OWNER_SID_UNAVAILABLE")
            # Store Python redirects LOCALAPPDATA. Native tools need its physical path.
            subprocess.run(["icacls", str(target.resolve()), "/inheritance:r", "/grant:r", f"*{sid}:(F)"], capture_output=True, check=True, timeout=10)
        else:
            os.chmod(target, 0o600)
        with os.fdopen(descriptor, "w", encoding="ascii") as stream:
            descriptor = None
            stream.write(secrets.token_urlsafe(32)+"\n")
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        if descriptor is not None:
            os.close(descriptor)
    return {"created": True, "path": str(target.resolve())}
