#!/usr/bin/env python3
"""Idempotent generation of the cascade secrets in `pb kv`.

    gen_secret.py --type TYPE --prefix cascade/entries/<alias>/reality [--cn NAME] [--force]

Nothing secret is printed. Output: "created <path>" / "rotated <path>" / "exists <path>". The secret specs are
cascade_*_secret_specs in ansible/group_vars/all.yml — Ansible runs this command itself (`make secrets`, every key at
once with `make secrets-rotate`). --force rotates an existing secret.
Types:
  uuid          UUID4                                        → <prefix>
  reality       an X25519 pair (sing-box generate)           → <prefix>_private_key, <prefix>_public_key
  wg            a WireGuard key pair (sing-box generate)     → <prefix>_private_key, <prefix>_public_key
  short_id      8 bytes of hex (the Reality short_id)        → <prefix>
  ss_password   base64(16 bytes) for 2022-blake3-aes-128-gcm → <prefix>
  password      a 24-byte urlsafe token                      → <prefix>
  port          random 20000–60000                           → <prefix>
  selfsigned    an ECC P-256 certificate for 10 years        → <prefix>_cert, <prefix>_key (--cn is required)
"""
from __future__ import annotations

import argparse
import base64
import secrets
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path


def pb(*args: str, value: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["pb", *args], input=value, capture_output=True, text=True)


def has(path: str) -> bool:
    return pb("kv", "get", path).returncode == 0


def ensure(path: str, value: str, force: bool) -> str:
    if has(path):
        if not force:
            return f"exists {path}"
        status = "rotated"
    else:
        status = "created"
    r = pb("kv", "set", path, value=value)
    if r.returncode != 0:
        sys.exit(f"gen_secret: pb kv set {path}: {r.stderr.strip()}")
    return f"{status} {path}"


def gen_keypair(kind: str) -> tuple[str, str]:
    try:
        r = subprocess.run(["sing-box", "generate", f"{kind}-keypair"], capture_output=True, text=True, check=True)
    except (FileNotFoundError, subprocess.CalledProcessError) as e:
        sys.exit(f"gen_secret: sing-box is needed on the controller (brew install sing-box): {e}")
    fields = dict(line.split(":", 1) for line in r.stdout.strip().splitlines())
    return fields["PrivateKey"].strip(), fields["PublicKey"].strip()


def ensure_pair(kind: str, p: str, force: bool) -> None:
    if has(f"{p}_private_key") and not force:
        print(f"exists {p}_private_key")
        return
    priv, pub = gen_keypair(kind)
    print(ensure(f"{p}_private_key", priv, force))
    print(ensure(f"{p}_public_key", pub, force))


def gen_selfsigned(cn: str) -> tuple[str, str]:
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
                        "-nodes", "-keyout", f"{d}/key.pem", "-out", f"{d}/cert.pem", "-days", "3650",
                        "-subj", f"/CN={cn}"], check=True, capture_output=True)
        return Path(f"{d}/cert.pem").read_text(), Path(f"{d}/key.pem").read_text()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--type", required=True, choices=["uuid", "reality", "wg", "short_id", "ss_password", "password",
                                                       "port", "selfsigned"])
    ap.add_argument("--prefix", required=True)
    ap.add_argument("--cn", help="the name (CN) of a self-signed certificate — required for --type selfsigned")
    ap.add_argument("--force", action="store_true", help="overwrite an existing secret (rotation)")
    a = ap.parse_args()
    if a.type == "selfsigned" and not a.cn:
        ap.error("--type selfsigned needs --cn")
    p = a.prefix
    if a.type == "uuid":
        print(ensure(p, str(uuid.uuid4()), a.force))
    elif a.type in ("reality", "wg"):
        ensure_pair(a.type, p, a.force)
    elif a.type == "short_id":
        print(ensure(p, secrets.token_hex(8), a.force))
    elif a.type == "ss_password":
        print(ensure(p, base64.b64encode(secrets.token_bytes(16)).decode(), a.force))
    elif a.type == "password":
        print(ensure(p, secrets.token_urlsafe(24), a.force))
    elif a.type == "port":
        print(ensure(p, str(secrets.randbelow(40000) + 20000), a.force))
    elif a.type == "selfsigned":
        if has(f"{p}_cert") and not a.force:
            print(f"exists {p}_cert")
        else:
            cert, key = gen_selfsigned(a.cn)
            print(ensure(f"{p}_cert", cert, a.force))
            print(ensure(f"{p}_key", key, a.force))
    return 0


if __name__ == "__main__":
    sys.exit(main())
