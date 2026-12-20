#!/usr/bin/env python3
"""Self-test of the Reality leg on the server (run it ON the server: `pb ssh <alias> "python3 -" < reality_selftest.py`).

Builds a sing-box client from the server's /etc/sing-box/config.json (vless + Reality → 127.0.0.1:<port of
in-reality>) for every inbound mode — mux (flow "") and Vision — and drives a pair of requests through it. Loopback
does not pass through the provider: the check spends no budget of TLS connections (docs/censorship-notes.md) and
does not depend on TCP "poisoning" between the client and the entry. It tells "the entry is broken" from "the path
client → entry is broken".

Prints only codes and timings; the secrets (keys, UUID, port) are read on the server and never printed.
"""
import base64
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SRV = "/etc/sing-box/config.json"
MUX = {"enabled": True, "protocol": "yamux", "padding": True, "max_connections": 2}
TESTS = ("https://www.gstatic.com/generate_204", "https://api.ipify.org")


def x25519_pub(priv_b64u: str) -> str:
    """The Reality public key from the private one: raw 32 bytes → PKCS#8 DER → openssl → the last 32 bytes of the SPKI."""
    raw = base64.urlsafe_b64decode(priv_b64u + "=" * (-len(priv_b64u) % 4))
    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(bytes.fromhex("302e020100300506032b656e04220420") + raw)
        name = f.name
    try:
        spki = subprocess.run(["openssl", "pkey", "-inform", "DER", "-in", name, "-pubout", "-outform", "DER"],
                              capture_output=True, check=True).stdout
    finally:
        os.unlink(name)
    return base64.urlsafe_b64encode(spki[-32:]).decode().rstrip("=")


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def wait_port(port: int, t: float = 8.0) -> bool:
    end = time.time() + t
    while time.time() < end:
        try:
            socket.create_connection(("127.0.0.1", port), 0.3).close()
            return True
        except OSError:
            time.sleep(0.1)
    return False


def probe(mode: str, user: dict, inb: dict, port: int) -> bool:
    outbound = {
        "type": "vless", "tag": "t", "server": "127.0.0.1", "server_port": inb["listen_port"],
        "uuid": user["uuid"], "flow": user.get("flow", ""),
        "tls": {"enabled": True, "server_name": inb["tls"]["server_name"],
                "utls": {"enabled": True, "fingerprint": "safari"},
                "reality": {"enabled": True, "public_key": x25519_pub(inb["tls"]["reality"]["private_key"]),
                            "short_id": inb["tls"]["reality"]["short_id"][0]}},
    }
    if mode == "mux":
        outbound["multiplex"] = dict(MUX)
    cfg = {"log": {"level": "warn"},
           "inbounds": [{"type": "mixed", "tag": "in", "listen": "127.0.0.1", "listen_port": port}],
           "outbounds": [outbound], "route": {"final": "t"}}
    fd, path = tempfile.mkstemp(prefix="pb-selftest-", suffix=".json")
    with os.fdopen(fd, "w") as f:
        os.fchmod(f.fileno(), 0o600)
        json.dump(cfg, f)
    proc = subprocess.Popen(["sing-box", "run", "-c", path], stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ok = False
    try:
        if not wait_port(port):
            print("  %-6s the client did not start" % mode)
            return False
        for url in TESTS:
            t = time.time()
            r = subprocess.run(["curl", "-s", "-o", os.devnull, "--max-time", "15", "--socks5-hostname",
                                "127.0.0.1:%d" % port, "-w", "%{http_code}", url], capture_output=True, text=True)
            want = "204" if "generate_204" in url else "200"
            print("  %-6s %-34s %s %s %.0f ms" % (mode, url[8:42], r.stdout.strip() or "000",
                                                  "ok " if r.stdout.strip() == want else "FAIL", (time.time() - t) * 1000))
            ok = r.stdout.strip() == want
    finally:
        proc.terminate()
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            proc.kill()
        os.unlink(path)
    return ok


def main() -> int:
    srv = json.loads(Path(SRV).read_text())
    inb = next(i for i in srv["inbounds"] if i["type"] == "vless" and i.get("tls", {}).get("reality", {}).get("enabled"))
    print("selftest: Reality → 127.0.0.1:<%s>, target %s" % (inb["tag"], inb["tls"]["reality"]["handshake"]["server"]))
    modes = []
    for user in inb["users"]:
        mode = "vision" if user.get("flow") else "mux"
        if mode not in modes and (mode != "mux" or inb.get("multiplex", {}).get("enabled")):
            modes.append((mode, user))
    results = [probe(mode, user, inb, free_port()) for mode, user in modes]
    print("RESULT %s" % ("OK" if all(results) else "FAIL"))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
