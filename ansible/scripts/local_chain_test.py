#!/usr/bin/env python3
"""Local integration test of the chain without servers: exit + entries + client — sing-box processes on this Mac.

Input — the dry-run configs of `make check` (one-time secrets of the Keychain service dev.patchbay.pb.dryrun); the
topology comes from the rendered manifest (entries, devices). Scenarios:
 1. base: client → entry 1 (Reality + mux, the fingerprint from group_vars) → exit; the selectors `cascade` → reality;
    while everything lives, no new TLS connections to the entries and no Hysteria2 UDP packets (the provider's TLS
    connection counter — docs/censorship-notes.md)
 2. entry 1 fails (its port is closed): client errors → the agent moves the client to entry 2; the entry is back —
    the return (needs two entries)
 3. Reality is "cut" by a man in the middle on every entry (established connections die, new ones get RST):
    agent → Hysteria2 (obfs salamander); lifted → the return
 4. the leg of the Amnezia app: the WireGuard config of a second device (.conf from make client) → entry → exit;
    DNS through the tunnel (as the phone sends it), an RU domain direct from the entry, foreign ones through the exit
    (needs two devices)
Run: make chain-test. Working directory: /tmp/pb-render/chain (configs and process logs).
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

R = Path("/tmp/pb-render")
W = R / "chain"
MANIFEST = json.loads((R / "client" / "manifest.json").read_text())
ENTRIES: list[str] = MANIFEST["entries"]
OTHER_DEVICE = next((d for d in MANIFEST["devices"] if d != MANIFEST["device"]), None)
PROCS: dict[str, subprocess.Popen] = {}
LOGS: dict[str, io.TextIO] = {}


# ---------- processes and waiting ----------

def plain(path: Path) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", path.read_text(errors="replace"))


def tail(name: str, n: int = 6) -> str:
    return "\n".join(plain(W / f"{name}.log").strip().splitlines()[-n:])


def fail(label: str, detail: str = "") -> None:
    print("FAIL " + label + (f" — {detail}" if detail else ""))
    raise SystemExit(1)


def check(label: str, ok: bool, detail: str = "") -> None:
    if not ok:
        fail(label, detail)
    print("OK   " + label)


def wait_port(port: int, timeout: float = 15) -> None:
    end = time.time() + timeout
    while time.time() < end:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return
        except OSError:
            time.sleep(0.1)
    fail(f"port {port} did not open within {timeout:.0f} s")


def start(name: str, port: int | None) -> None:
    log = LOGS[name] = open(W / f"{name}.log", "w")  # noqa: SIM115 — the child writes into it; stop() closes it
    PROCS[name] = subprocess.Popen(["sing-box", "run", "-c", str(W / f"{name}.json"), "-D", str(W / f"{name}.state")],
                                   stdout=log, stderr=subprocess.STDOUT)
    if port is None:
        time.sleep(1.5)              # a UDP port cannot be checked with connect
    else:
        wait_port(port)


def stop(name: str) -> None:
    p = PROCS.pop(name, None)
    if p:
        p.terminate()
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            p.kill()
        p.wait()
    log = LOGS.pop(name, None)
    if log:
        log.close()


def stop_all() -> None:
    for name in list(PROCS):
        stop(name)


# ---------- client: curl and the Clash API ----------

def curl(port: int, url: str) -> str:
    r = subprocess.run(["curl", "-s", "--max-time", "12", "--socks5-hostname", f"127.0.0.1:{port}", url],
                       capture_output=True, text=True)
    return r.stdout


LAST_CURL = ""


def code(port: int, url: str = "https://www.gstatic.com/generate_204") -> str:
    global LAST_CURL
    t0 = time.time()
    r = subprocess.run(["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "--max-time", "12",
                        "--socks5-hostname", f"127.0.0.1:{port}", url], capture_output=True, text=True)
    err = r.stderr.strip()[-160:]
    if r.returncode and os.environ.get("PB_CHAIN_DEBUG"):
        v = subprocess.run(["curl", "-sv", "-o", "/dev/null", "--max-time", "6", "--socks5-hostname", f"127.0.0.1:{port}", url],
                           capture_output=True, text=True)
        err = " | ".join(v.stderr.strip().splitlines()[:4]) + " || " + v.stderr.strip()[-200:]
    LAST_CURL = f"curl rc={r.returncode} code={r.stdout.strip()} t={time.time() - t0:.1f}s {err}"
    if os.environ.get("PB_CHAIN_DEBUG"):
        print("     " + LAST_CURL)
    return r.stdout.strip()


def api(path: str, method: str = "GET", body: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request("http://127.0.0.1:19091" + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as r:
        raw = r.read()
    return json.loads(raw) if raw else None


def selected(group: str) -> str:
    return api(f"/proxies/{group}")["now"]


def safe(fn, *a) -> str:
    try:
        return str(fn(*a))
    except Exception:  # noqa: BLE001 — only for an error message
        return "?"


def wait_for(label: str, cond, timeout: float) -> float:
    """Waits for cond(); while waiting it drives traffic through the client — connection errors speed the agent up."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            if cond():
                return time.time() - t0
        except (urllib.error.URLError, OSError, ValueError, KeyError):
            pass
        code(28080)
        time.sleep(1)
    fail(label, f"not within {timeout:.0f} s; reality={safe(selected, 'reality')} "
                f"cascade={safe(selected, 'cascade')}\nlast curl: {LAST_CURL}\n{tail('client', 12)}")
    return timeout


# ---------- configs of the test ----------

def entry_port(alias: str, kind: str) -> int:
    i = ENTRIES.index(alias) + 1
    return {"vless": 38000 + 10 * i + 1, "hysteria2": 48000 + 10 * i + 1, "wireguard": 58000 + 10 * i + 1}[kind]


def prepare() -> int:
    if W.exists():
        subprocess.run(["rm", "-rf", str(W)], check=True)
    W.mkdir(parents=True)

    exit_c = json.loads((R / "exit" / "config.json").read_text())
    for c in exit_c["inbounds"]:
        c["listen"] = "127.0.0.1"
    exit_c["experimental"]["clash_api"]["external_controller"] = "127.0.0.1:19090"
    (W / "exit.json").write_text(json.dumps(exit_c))

    for i, alias in enumerate(ENTRIES):
        c = json.loads((R / f"entry-{alias}" / "config.json").read_text())
        for ib in c["inbounds"]:
            ib["listen"] = "127.0.0.1"
            ib["listen_port"] = entry_port(alias, ib["type"])
        for ep in c.get("endpoints", []):      # the WireGuard endpoint listens on every interface (there is no listen field)
            ep["listen_port"] = entry_port(alias, ep["type"])
        for o in c["outbounds"]:
            if "server" in o:      # leg B → the local exit (the ports are those of its config)
                o["server"] = "127.0.0.1"
        c["log"]["level"] = "debug" if i == 0 else "info"
        (W / f"entry-{i + 1}.json").write_text(json.dumps(c))

    client = json.loads((R / "client" / "mac.json").read_text())
    client["inbounds"][0]["listen_port"] = 28080
    client["log"]["level"] = "warn"     # as in production: the agent reads errors through /logs, not the process log
    client["log"]["output"] = str(W / "client.log")     # a log for the test only (in production it is not written)
    client["experimental"]["clash_api"]["external_controller"] = "127.0.0.1:19091"
    for o in client["outbounds"]:
        if o["type"] in ("vless", "hysteria2"):
            alias, kind = o["tag"].rsplit("-", 1)
            kind = "vless" if kind == "reality" else "hysteria2"
            o["server"] = "127.0.0.1"
            o["server_port"] = entry_port(alias, kind) + (300 if kind == "vless" else 0)   # Reality — through the relay
    (W / "client.json").write_text(json.dumps(client))
    return next(c["listen_port"] for c in exit_c["inbounds"] if c["type"] == "shadowsocks")


class Forwarder(threading.Thread):
    """A local TCP relay of the Reality port of an entry.
    mode = "open" — transparent; "reset" — new connections are accepted and cut at once (RST), established ones are
    cut by cut(): this is what "poisoning" of TCP to the entry by a man in the middle looks like. The entry stays alive."""

    def __init__(self, listen: int, target: int):
        super().__init__(daemon=True)
        self.listen, self.target, self.alive, self.sock, self.mode = listen, target, True, None, "open"
        self.active: set = set()
        self.lock = threading.Lock()

    def run(self) -> None:
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", self.listen))
        self.sock.listen(16)
        self.sock.settimeout(0.5)
        while self.alive:
            try:
                c, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            if self.mode == "reset":
                self.rst(c)
            else:
                threading.Thread(target=self.pipe, args=(c,), daemon=True).start()

    @staticmethod
    def rst(s: socket.socket) -> None:
        with contextlib.suppress(OSError):
            s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        with contextlib.suppress(OSError):
            s.close()

    def pipe(self, c: socket.socket) -> None:
        u = None
        try:
            u = socket.create_connection(("127.0.0.1", self.target), timeout=5)
            with self.lock:
                self.active.update((c, u))

            def pump(src, dst):
                try:
                    while True:
                        d = src.recv(65536)
                        if not d:
                            break
                        dst.sendall(d)
                except OSError:
                    pass
                finally:
                    for s in (src, dst):
                        with contextlib.suppress(OSError):
                            s.shutdown(socket.SHUT_RDWR)
            ts = [threading.Thread(target=pump, args=(a, b), daemon=True) for a, b in ((c, u), (u, c))]
            for t in ts:
                t.start()
            for t in ts:
                t.join(60)
        except OSError:
            pass
        finally:
            with self.lock:
                self.active.discard(c)
                if u:
                    self.active.discard(u)
            c.close()

    def cut(self) -> None:
        """Cuts the established connections (both sides)."""
        with self.lock:
            socks, self.active = list(self.active), set()
        for s in socks:
            self.rst(s)

    def close(self) -> None:
        self.alive = False
        if self.sock:
            self.sock.close()
        self.cut()


FORWARDERS: list[Forwarder] = []


def forwarders(mode: str) -> None:
    """The Reality relays of every entry: created once, afterwards only the mode changes."""
    if not FORWARDERS:
        for alias in ENTRIES:
            f = Forwarder(entry_port(alias, "vless") + 300, entry_port(alias, "vless"))
            f.start()
            FORWARDERS.append(f)
        for f in FORWARDERS:
            wait_port(f.listen)
    for f in FORWARDERS:
        f.mode = mode
        if mode == "reset":
            f.cut()


def start_agent() -> subprocess.Popen:
    """The leg A agent as in production (`cascade-agent run`), with short pauses — on the Clash API of the test client."""
    cfg = json.loads((R / "client" / "agent.json").read_text())
    cfg.update(api="127.0.0.1:19091", error_strikes=2, error_window=20, cooldown=6, tick=1, soak_period=2, manual_ttl=60)
    (W / "agent.json").write_text(json.dumps(cfg))
    env = {**dict(os.environ), "PB_AGENT_CONFIG": str(W / "agent.json"), "PB_LANG": "en"}
    agent = Path(__file__).resolve().parents[2] / "bin" / "cascade-agent"
    out = LOGS["agent"] = open(W / "agent-stderr.log", "w")  # noqa: SIM115 — the child writes into it; stop() closes it
    PROCS["agent"] = subprocess.Popen([sys.executable, str(agent), "run"], env=env, stdout=out, stderr=subprocess.STDOUT)
    time.sleep(1.0)                                              # the time to connect to /logs
    return PROCS["agent"]


def entry_conns(kind: str) -> int:
    """Connections accepted by the entries per inbound type: vless = Reality TCP connections (not mux streams), hysteria2 = UDP."""
    if kind == "vless":
        pat = r"inbound/vless\[[^\]]*\]: inbound connection from"
    else:
        pat = r"inbound/hysteria2\["
    return sum(len(re.findall(pat, plain(W / f"entry-{i}.log"))) for i in range(1, len(ENTRIES) + 1))


def routed_via(log: str, domain: str):
    """Where the route sent the connection with this SNI: the route(...) decision right after the sniff line (or None)."""
    lines = log.splitlines()
    for i, line in enumerate(lines):
        if "sniffed protocol: tls, domain: " + domain in line:
            for nxt in lines[i + 1:i + 4]:
                m = re.search(r"=> route\(([^)]+)\)", nxt) or \
                    re.search(r"outbound/[a-z0-9]+\[([^\]]+)\]: outbound (?:multiplex )?connection to", nxt)
                if m:
                    return m.group(1)
    return None


def scenario_wg() -> None:
    """4. The leg of the Amnezia app: the WireGuard config of a second device + the DNS/RU split on the entry."""
    entry = ENTRIES[0]
    conf = Path(MANIFEST["wg_confs"][f"{OTHER_DEVICE}/{entry}"]).read_text()
    kv = dict(re.findall(r"^(PrivateKey|Address|PublicKey|Endpoint)\s*=\s*(.+)$", conf, re.M))
    wg_client = {
        "log": {"level": "info"},
        # DNS as on the phone: the query goes into the tunnel to 1.1.1.1, is intercepted and answered by the entry
        "dns": {"servers": [{"type": "udp", "tag": "tunnel-dns", "server": "1.1.1.1", "server_port": 53, "detour": "wg"}],
                "final": "tunnel-dns"},
        "inbounds": [{"type": "mixed", "tag": "in", "listen": "127.0.0.1", "listen_port": 28081}],
        # client WireGuard in sing-box >= 1.11 — also an endpoint (used as an outbound)
        "endpoints": [{"type": "wireguard", "tag": "wg", "mtu": 1400, "address": [kv["Address"]], "private_key": kv["PrivateKey"],
                       "peers": [{"address": "127.0.0.1", "port": entry_port(entry, "wireguard"),
                                  "public_key": kv["PublicKey"], "allowed_ips": ["0.0.0.0/0"]}]}],
        "route": {"default_domain_resolver": "tunnel-dns", "rules": [{"action": "sniff"}, {"protocol": "dns", "action": "hijack-dns"}],
                  "final": "wg"},
    }
    (W / "wg-client.json").write_text(json.dumps(wg_client))
    start("wg-client", 28081)
    c = code(28081)
    check("4a WireGuard config of the second device → entry → exit (generate_204)", c == "204",
          f"code={c}\n--- wg-client:\n{tail('wg-client')}\n--- entry-1:\n{tail('entry-1')}")
    trace = curl(28081, "https://chatgpt.com/cdn-cgi/trace")
    check("4b WireGuard: the exit address is visible through the cascade (cdn-cgi/trace)", "loc=" in trace, trace[:120])
    curl(28081, "https://www.gosuslugi.ru/")
    curl(28081, "https://www.gstatic.com/generate_204")
    time.sleep(0.5)
    log = plain(W / "entry-1.log")
    check("4c entry: an RU domain goes direct (routing by SNI, the entry log)",
          routed_via(log, "www.gosuslugi.ru") == "direct",
          "\n".join(line for line in log.splitlines() if "gosuslugi" in line)[-700:])
    check("4d entry: a foreign domain → the exit (routing by SNI, the entry log)",
          str(routed_via(log, "www.gstatic.com")).startswith("to-exit"),
          "\n".join(line for line in log.splitlines() if "gstatic" in line)[-700:])
    check("4e DNS through the tunnel is accepted by the entry (dns: exchanged)",
          re.search(r"dns: exchanged www\.gstatic\.com", log) is not None,
          "\n".join(line for line in log.splitlines() if "dns" in line.lower())[-700:])
    check("4f DNS of a foreign domain goes through the exit (a 1.1.1.1:53 packet via to-exit in the entry log)",
          re.search(r"to-exit-\w+\]: outbound multiplex packet connection to 1\.1\.1\.1:53", log) is not None,
          "\n".join(line for line in log.splitlines() if "1.1.1.1" in line)[-500:])
    stop("wg-client")


def main() -> int:
    ss_port = prepare()

    start("exit", ss_port)
    for i, alias in enumerate(ENTRIES):
        start(f"entry-{i + 1}", entry_port(alias, "vless"))
    forwarders("open")
    start("client", 28080)

    # 1. base
    wait_for("1a the cascade answers", lambda: code(28080) == "204", 40)
    print("OK   1a cascade: client → entry 1 → exit (Reality + mux, the fingerprint from group_vars)")
    trace = curl(28080, "https://chatgpt.com/cdn-cgi/trace")
    check("1b the internet is reachable through the cascade (cdn-cgi/trace)", "loc=" in trace and "colo=" in trace, trace[:120])
    check("1c priority: cascade → reality, reality → entry 1",
          selected("cascade") == "reality" and selected("reality") == f"{ENTRIES[0]}-reality",
          f"cascade={safe(selected, 'cascade')} reality={safe(selected, 'reality')}")
    # mux: the requests ride the ready TLS connections of the entries — no new ones are opened (the provider's TLS counter)
    code(28080)
    time.sleep(1)
    tls0, hy20 = entry_conns("vless"), entry_conns("hysteria2")
    last = ""
    for _ in range(6):
        last = code(28080)
        time.sleep(1)
    tls1 = entry_conns("vless")
    check("1d six requests in a row — no new TLS connections to the entries (mux)",
          last == "204" and tls1 == tls0,
          f"code={last}; Reality TLS connections on the entries: was {tls0}, now {tls1}")
    time.sleep(12)     # silence: the agent is not started yet, there is no urltest on the client — no handshakes, no UDP beacons
    check("1e idle, the client opens no new connections: neither Reality TLS, nor Hysteria2 UDP",
          entry_conns("vless") == tls1 and entry_conns("hysteria2") == hy20,
          f"Reality: {tls1} → {entry_conns('vless')}; Hysteria2: {hy20} → {entry_conns('hysteria2')}")

    start_agent()                                                 # the daemon: client errors → decisions → selectors

    # 2. entry 1 fails (the port is closed): the client's mux session to it dies, new connections are refused;
    #    the client's errors are enough for the agent to move Reality to entry 2 (there are no scheduled probes)
    if len(ENTRIES) > 1:
        t0 = time.time()
        stop("entry-1")
        wait_for("2 the cascade survives the failure of entry 1",
                 lambda: selected("reality") == f"{ENTRIES[1]}-reality" and code(28080) == "204", 45)
        check("2 entry 1 failed: the agent moved the client to entry 2 in %.1f s, the cascade lives" % (time.time() - t0), True)
        start("entry-1", entry_port(ENTRIES[0], "vless"))
        t0 = time.time()
        wait_for("2b the return", lambda: selected("reality") == f"{ENTRIES[0]}-reality" and code(28080) == "204", 40)
        check("2b entry 1 is back: one probe after the pause — the agent returned Reality to entry 1 in %.1f s"
              % (time.time() - t0), True)
    else:
        print("SKIP 2  entry failover: one entry in the topology")

    # 3. Reality is "cut" by a man in the middle on every entry (established connections die, new ones get RST):
    #    agent → Hysteria2; lifted → the return
    t0 = time.time()
    forwarders("reset")
    wait_for("3a Reality is closed", lambda: selected("cascade") == "hy2" and code(28080) == "204", 60)
    check("3a Reality is cut on every entry: the agent moved the client to Hysteria2 (obfs salamander) in %.1f s, the cascade lives"
          % (time.time() - t0), True)
    check("3b the reserve is really used", selected("hy2").endswith("-hy2"), f"hy2={safe(selected, 'hy2')}")
    t0 = time.time()
    forwarders("open")
    wait_for("3c Reality is open", lambda: selected("cascade") == "reality" and code(28080) == "204", 45)
    check("3c Reality is available again: the agent returned the client to Reality in %.1f s" % (time.time() - t0), True)
    stop("agent")
    stop_all()

    # 4. the leg of the Amnezia app (WireGuard) and the rules of the entry
    start("exit", ss_port)
    start("entry-1", entry_port(ENTRIES[0], "vless"))
    if OTHER_DEVICE:
        scenario_wg()
    else:
        print("SKIP 4  WireGuard leg of a second device: one device in the topology")
    stop_all()

    agent_log = plain(W / "agent.log") if (W / "agent.log").exists() else ""
    check("3d the agent log holds the drop, the return and the move of the selectors",
          "DOWN " in agent_log and "UP " in agent_log and "ROUTE " in agent_log, agent_log[-700:])
    soak = plain(W / "soak.tsv") if (W / "soak.tsv").exists() else ""
    check("3e the soak log is written", "cascade=hy2" in soak and "cascade=reality" in soak, soak[-400:])
    print("ALL OK")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    finally:
        for f in FORWARDERS:
            f.close()
        stop_all()
