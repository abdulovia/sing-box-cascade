#!/usr/bin/env python3
"""WG-live: is the WireGuard leg to an entry available from the network where the script runs?

At home the phone needs this leg: Reality+Vision without mux falls under the TLS connection counter
(docs/architecture.md). The DPI recognises plain WireGuard by the handshake, and providers cut it differently: at
once, or a minute or two after the session is established. So the script starts a temporary sing-box with a WireGuard
endpoint taken from a ready .conf (make client: <device>-wg-<entry>.conf — every device has its own peer) and drives
requests and downloads through the tunnel for a few minutes. Only response codes, sizes and speeds are printed; IP
addresses, ports and keys are not.

    python3 wg_live_test.py [--conf <path>.conf] [--entry <alias>] [--rounds 12] [--interval 15]

0/N from the first round — the handshake does not pass; failures that start a minute or two later — the session is
being cut; N/N — the leg works from this network. Exit status: 0 — RESULT OK, 1 — RESULT FAIL, 2 — cannot run.
"""

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

TEST_URL = "https://www.gstatic.com/generate_204"
DL_URL = "https://speed.cloudflare.com/__down?bytes=2000000"
ADDR_RE = re.compile(
    r"\[(?:[0-9a-f]{0,4}:){2,7}[0-9a-f]{1,4}\](?::\d+)?"  # IPv6 (in brackets, with a port or without)
    r"|(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?"       # IPv4 with a port or without
)
CLIENT_DIR = Path(os.path.expanduser("~/.config/pb/clients"))


def mask(text: str) -> str:
    return re.sub(r"(?<=:)\d{2,5}\b", "<port>", ADDR_RE.sub("<addr>", text))


def default_conf(entry: str | None) -> str:
    """<device>-wg-<entry>.conf of this Mac's device, taken from the manifest that `make client` writes."""
    manifest = json.loads((CLIENT_DIR / "manifest.json").read_text())
    return manifest["wg_confs"]["%s/%s" % (manifest["device"], entry or manifest["entries"][0])]


def curl(port: int, url: str, timeout: int) -> list:
    r = subprocess.run(
        ["curl", "-s", "-o", "/dev/null",
         "-w", "%{http_code} %{time_total} %{size_download} %{speed_download}",
         "--max-time", str(timeout), "--socks5-hostname", f"127.0.0.1:{port}", url],
        capture_output=True, text=True)
    return (r.stdout.split() + ["?"] * 4)[:4]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--conf", help="a WireGuard config of the device from ~/.config/pb/clients (after make client); "
                                   "default: the config for the primary entry from the manifest")
    ap.add_argument("--entry", help="the entry alias for the default config (default: the primary entry)")
    ap.add_argument("--rounds", type=int, default=12, help="rounds of «request + download» (default 12)")
    ap.add_argument("--interval", type=float, default=15.0, help="pause between the rounds, s (default 15)")
    ap.add_argument("--port", type=int, default=2083, help="mixed port of the temporary sing-box on 127.0.0.1")
    a = ap.parse_args()

    try:
        conf = a.conf or default_conf(a.entry)
        with open(conf, encoding="utf-8") as f:
            text = f.read()
    except (OSError, ValueError, KeyError) as e:
        print(f"Cannot read the WireGuard config ({type(e).__name__}): a *-wg-<entry>.conf from make client is needed (--conf).")
        return 2
    kv = dict(re.findall(r"^(PrivateKey|Address|PublicKey|Endpoint|MTU)\s*=\s*(.+)$", text, re.M))
    missing = [k for k in ("PrivateKey", "Address", "PublicKey", "Endpoint") if k not in kv]
    if missing:
        print(f"{conf} lacks the fields: {', '.join(missing)}")
        return 2
    host, _, peer_port = kv["Endpoint"].strip().rpartition(":")

    work = tempfile.mkdtemp(prefix="pb-wg-live-")
    os.chmod(work, 0o700)
    cfg = {
        "log": {"level": "info"},
        # DNS as on the phone: the query goes into the tunnel to 1.1.1.1, is intercepted and answered by the entry
        "dns": {"servers": [{"type": "udp", "tag": "tunnel-dns", "server": "1.1.1.1", "server_port": 53, "detour": "wg"}],
                "final": "tunnel-dns"},
        "inbounds": [{"type": "mixed", "tag": "in", "listen": "127.0.0.1", "listen_port": a.port}],
        # client WireGuard in sing-box >= 1.11 — an endpoint (used as an outbound)
        "endpoints": [{"type": "wireguard", "tag": "wg", "mtu": int(kv.get("MTU", "1400")),
                       "address": [kv["Address"].strip()], "private_key": kv["PrivateKey"].strip(),
                       "peers": [{"address": host.strip("[]"), "port": int(peer_port),
                                  "public_key": kv["PublicKey"].strip(), "allowed_ips": ["0.0.0.0/0"]}]}],
        "route": {"default_domain_resolver": "tunnel-dns",
                  "rules": [{"action": "sniff"}, {"protocol": "dns", "action": "hijack-dns"}],
                  "final": "wg"},
    }
    cfg_path = os.path.join(work, "config.json")
    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump(cfg, f)
    os.chmod(cfg_path, 0o600)
    log_path = os.path.join(work, "sing-box.log")

    ok, first_fail, started = 0, None, time.time()
    with open(log_path, "w") as log:
        proc = subprocess.Popen(["sing-box", "run", "-c", cfg_path, "-D", work], stdout=log, stderr=subprocess.STDOUT)
        try:
            for _ in range(50):  # waiting for the mixed port
                try:
                    with socket.create_connection(("127.0.0.1", a.port), timeout=0.2):
                        break
                except OSError:
                    if proc.poll() is not None:
                        break
                    time.sleep(0.2)
            if proc.poll() is not None:
                print("The temporary sing-box did not start:")
                print("\n".join(mask(line) for line in Path(log_path).read_text().splitlines()[-8:]))
                return 2

            for i in range(1, a.rounds + 1):
                t = time.time()
                page, dl = curl(a.port, TEST_URL, 20), curl(a.port, DL_URL, 60)
                good = page[0] == "204" and dl[0] == "200"
                ok += good
                if not good and first_fail is None:
                    first_fail = round(time.time() - started)
                mb, mbit = (float(dl[2]) / 1e6, float(dl[3]) * 8 / 1e6) if dl[0] == "200" else (0.0, 0.0)
                print(f"round {i:>2}  t+{t - started:3.0f} s  generate_204 {page[0]} in {page[1]} s   "
                      f"download {dl[0]}: {mb:.1f} MB, {mbit:.1f} Mbit/s" + ("" if good else "   ← FAIL"),
                      flush=True)
                if i < a.rounds:
                    time.sleep(a.interval)
        finally:
            proc.terminate()
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()

    print(f"\nRESULT {'OK' if ok == a.rounds else 'FAIL'}: {ok}/{a.rounds} rounds in {time.time() - started:.0f} s"
          + (f"; the first failure at second {first_fail}" if first_fail is not None else ""))
    if ok != a.rounds:
        with open(log_path, encoding="utf-8") as f:
            lines = [mask(line) for line in f.read().splitlines()]
        print("--- log of the temporary sing-box (addresses and ports replaced), last lines:")
        print("\n".join(lines[-12:]))
    shutil.rmtree(work, ignore_errors=True)
    return 0 if ok == a.rounds else 1


if __name__ == "__main__":
    sys.exit(main())
