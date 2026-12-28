"""Tests for pb: a fake `security` (Keychain) and fake ssh/scp/rsync, with HOME, PB_HOME and the index isolated.

Run: python3 -m unittest discover -s tests
"""
import ast
import base64
import hashlib
import importlib.util
import json
import os
import socketserver
import string
import subprocess
import sys
import tempfile
import threading
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PB = REPO / "bin" / "pb"
FAKE_KC = REPO / "tests" / "fakes" / "security"
FAKE_TOOL = REPO / "tests" / "fakes" / "fake-tool"
IP_WEB, IP_EXIT, IP_PW = "203.0.113.7", "198.51.100.42", "192.0.2.55"   # documentation ranges only
IPS = (IP_WEB, IP_EXIT, IP_PW)
INDEX = "root/inventory/servers.json"


class EchoHandler(socketserver.BaseRequestHandler):
    def handle(self):
        while True:
            data = self.request.recv(65536)
            if not data:
                break
            self.request.sendall(data)


def placeholders(text: str) -> list:
    return sorted(f for _, f, _, _ in string.Formatter().parse(text) if f)


class PbTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cls_tmp = tempfile.TemporaryDirectory()
        key = Path(cls.cls_tmp.name) / "testkey"
        subprocess.run(["ssh-keygen", "-t", "ed25519", "-N", "", "-q", "-f", str(key)], check=True)
        cls.key = key
        cls.echo = socketserver.ThreadingTCPServer(("127.0.0.1", 0), EchoHandler)
        cls.echo.daemon_threads = True
        threading.Thread(target=cls.echo.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.echo.shutdown()
        cls.cls_tmp.cleanup()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        (t / "root" / "inventory").mkdir(parents=True)
        (t / "home").mkdir()
        self.t = t
        self.kc = t / "kc.json"
        self.ssh_log = t / "ssh.log"
        self.env = {**os.environ,
                    "PB_HOME": str(t / "home" / "pb"), "PB_INVENTORY": str(t / INDEX), "PB_LANG": "en",
                    "HOME": str(t / "home"), "PB_SECURITY_BIN": str(FAKE_KC), "PB_SSH": str(FAKE_TOOL),
                    "PB_SCP": str(FAKE_TOOL), "PB_RSYNC": str(FAKE_TOOL),
                    "FAKE_KC_FILE": str(self.kc), "FAKE_SSH_LOG": str(self.ssh_log)}
        self.env.pop("PB_SERVICE", None)
        self.env.pop("PB_ASKPASS_ALIAS", None)

    def tearDown(self):
        self.tmp.cleanup()

    # --- helpers ---
    def env_with(self, **changes):
        env = dict(self.env)
        for key, value in changes.items():
            if value is None:
                env.pop(key, None)
            else:
                env[key] = str(value)
        return env

    def pb(self, *args, input=None, env=None):
        return subprocess.run([sys.executable, str(PB), *args], input=input, capture_output=True, text=True,
                              env=env or self.env)

    def ok(self, *args, **kw):
        r = self.pb(*args, **kw)
        if r.returncode != 0:
            self.fail(f"pb {' '.join(args)} → rc={r.returncode}\nstdout: {r.stdout}\nstderr: {r.stderr}")
        return r

    def add_web(self, env=None):
        self.ok("add", "web", "--ip", IP_WEB, "--key", str(self.key), "--provider", "test", "--role", "entry", env=env)

    def add_exit(self):
        self.ok("add", "exit", "--ip", IP_EXIT, "--key", str(self.key), "--role", "exit", "--jump", "web")

    def records(self):
        if not self.ssh_log.exists():
            return []
        return [json.loads(line) for line in self.ssh_log.read_text().splitlines()]

    def assert_no_ip(self, text):
        for ip in IPS:
            self.assertNotIn(ip, text)

    def inventory(self):
        return (self.t / INDEX).read_text()

    def generated(self):
        return (self.t / "home" / ".ssh" / "config.d" / "pb.conf").read_text()

    # --- tests ---
    def test_add_and_ls_do_not_print_ip(self):
        self.add_web()
        r = self.ok("ls")
        self.assertIn("web", r.stdout)
        self.assertIn("test", r.stdout)
        self.assert_no_ip(r.stdout)

    def test_index_has_no_secrets(self):
        self.add_web()
        text = self.inventory()
        self.assert_no_ip(text)
        self.assertNotIn("PRIVATE KEY", text)
        self.assertIn('"fields"', text)
        kc = json.loads(self.kc.read_text())
        b64 = lambda k: base64.b64decode(kc[k]).decode()  # noqa: E731
        self.assertEqual(b64("dev.patchbay.pb/web/ip"), IP_WEB)
        self.assertIn("PRIVATE KEY", b64("dev.patchbay.pb/web/ssh_key"))
        self.assertNotIn("PRIVATE KEY", self.kc.read_text(), "Keychain values are base64")

    def test_ssh_temp_config_no_ip_in_argv(self):
        self.add_web()
        self.ok("ssh", "web", "uptime", "-v")
        rec = self.records()[-1]
        self.assertEqual(rec["argv"][0], "-F")
        self.assertEqual(rec["argv"][2:], ["web", "uptime", "-v"])
        self.assert_no_ip(" ".join(rec["argv"]))
        self.assertIn(f"HostName {IP_WEB}", rec["config"])
        self.assertEqual(rec["cfg_mode"], "0o600")
        self.assertEqual(rec["key_modes"], {"web.key": "0o600"})
        self.assertTrue(rec["key_ok"], "the key reaches ssh intact")
        self.assertFalse(Path(rec["argv"][2]).exists(), "the temporary config was removed")

    def test_ssh_scrubs_ip_from_stderr(self):
        self.add_web()
        env = self.env_with(FAKE_SSH_RC="255", FAKE_SSH_PRINT_HOST="1")
        r = self.pb("ssh", "web", "true", env=env)
        self.assertEqual(r.returncode, 255)
        self.assertIn("<web>", r.stderr)
        self.assertIn("Operation timed out", r.stderr)
        self.assert_no_ip(r.stderr + r.stdout)

    def test_ssh_jump_chain(self):
        self.add_web()
        self.add_exit()
        self.ok("ssh", "exit", "true")
        rec = self.records()[-1]
        self.assertIn("ProxyJump web", rec["config"])
        self.assertIn(f"HostName {IP_WEB}", rec["config"])
        self.assertIn(f"HostName {IP_EXIT}", rec["config"])
        self.assert_no_ip(" ".join(rec["argv"]))
        self.assertEqual(rec["key_modes"], {"web.key": "0o600", "exit.key": "0o600"})

    def test_jump_cycle_rejected(self):
        self.add_web()
        self.add_exit()
        r = self.pb("set", "web", "jump", "exit")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("cycle", r.stderr)

    def test_scp_and_rsync(self):
        self.add_web()
        self.ok("scp", "web:/tmp/x", ".")
        rec = self.records()[-1]
        self.assert_no_ip(" ".join(rec["argv"]))
        self.assertEqual(rec["argv"][-2:], ["web:/tmp/x", "."])
        self.ok("rsync", "-a", "./x", "web:/tmp/")
        rec = self.records()[-1]
        self.assert_no_ip(" ".join(rec["argv"]))
        self.assertEqual(rec["argv"][0], "-e")
        self.assertIn(" -F ", rec["argv"][1])
        self.assertEqual(rec["argv"][2:], ["-a", "./x", "web:/tmp/"])

    def test_password_server_askpass(self):
        self.ok("add", "pw", "--ip", IP_PW, "--password-stdin", input="s3cret\n")
        self.ok("ssh", "pw", "true")
        rec = self.records()[-1]
        self.assertEqual(rec["env"]["SSH_ASKPASS_REQUIRE"], "force")
        self.assertTrue(rec["env"]["SSH_ASKPASS"].endswith("bin/pb-askpass"))
        r = subprocess.run([rec["env"]["SSH_ASKPASS"], f"root@{IP_PW}'s password: "], capture_output=True, text=True,
                           env=self.env)
        self.assertEqual(r.stdout, "s3cret", "ssh runs SSH_ASKPASS without a subcommand — the wrapper returns the password")
        self.assertEqual(rec["env"]["PB_ASKPASS_ALIAS"], "pw")
        self.assertEqual(rec["key_modes"], {})
        r = self.ok("askpass", f"root@{IP_PW}'s password: ")
        self.assertEqual(r.stdout, "s3cret")
        r = self.ok("askpass", f"(root@{IP_PW}) Password: ")
        self.assertEqual(r.stdout, "s3cret")
        self.ok("ls")

    def test_run_env_injection(self):
        self.add_web()
        r = self.ok("run", "web/ip", "--", "sh", "-c", 'echo "[$PB_SECRET]"')
        self.assertEqual(r.stdout, f"[{IP_WEB}]\n")
        self.assert_no_ip(r.stderr)
        r = self.ok("run", "-s", "web/ip", "--", 'echo "ip=$PB_SECRET user=$PB_WEB_SSH_USER"')
        self.assertEqual(r.stdout, f"ip={IP_WEB} user=\n")
        r = self.ok("run", "web", "--", "sh", "-c", 'echo "${#PB_WEB_SSH_KEY}"')
        self.assertNotEqual(r.stdout.strip(), "0")
        r = self.pb("run", "web/panel_url", "--", "true")
        self.assertNotEqual(r.returncode, 0)

    def test_kv_roundtrip(self):
        self.ok("kv", "set", "cascade/exit/ss_password", input="abc-123\n")
        r = self.ok("kv", "ls")
        self.assertEqual(r.stdout.strip(), "cascade/exit/ss_password")
        r = self.ok("run", "cascade/exit/ss_password", "--", "sh", "-c", 'echo "$PB_KV_CASCADE_EXIT_SS_PASSWORD"')
        self.assertEqual(r.stdout, "abc-123\n")
        r = self.ok("kv", "get", "cascade/exit/ss_password")
        self.assertEqual(r.stdout, "abc-123\n")
        self.ok("kv", "set", "cascade/exit/uuid", input="id-1\n")
        self.ok("kv", "set", "other/token", input="tok\n")
        self.assertEqual(json.loads(self.ok("kv", "dump", "cascade/exit/").stdout),
                         {"cascade/exit/ss_password": "abc-123", "cascade/exit/uuid": "id-1"})
        self.assertEqual(set(json.loads(self.ok("kv", "dump").stdout)),
                         {"cascade/exit/ss_password", "cascade/exit/uuid", "other/token"})
        self.assertEqual(self.ok("kv", "dump", "nothing/").stdout, "{}\n")
        self.ok("kv", "rm", "cascade/exit/ss_password")
        self.ok("kv", "rm", "cascade/exit/uuid")
        self.ok("kv", "rm", "other/token")
        self.assertEqual(self.ok("kv", "ls").stdout.strip(), "(empty)")

    def test_ssh_config_has_no_ip_and_jump_via(self):
        self.add_web()
        self.add_exit()
        self.ok("ssh-config")
        gen = self.generated()
        self.assert_no_ip(gen)
        self.assertIn("connect web", gen)
        self.assertIn("connect exit --via web", gen)
        key = self.t / "home" / "pb" / "keys" / "web"
        self.assertEqual(oct(key.stat().st_mode & 0o777), "0o600")
        user_cfg = (self.t / "home" / ".ssh" / "config").read_text()
        self.assertTrue(user_cfg.startswith("Include "))
        self.ok("keys", "prune")
        self.assertFalse(key.exists())

    def test_connect_shuttles_bytes(self):
        port = self.echo.server_address[1]
        self.ok("add", "echo", "--ip", "127.0.0.1", "--port", str(port), "--key", str(self.key))
        r = self.ok("connect", "echo", input="hello")
        self.assertEqual(r.stdout, "hello")

    def test_connect_via_jump(self):
        port = self.echo.server_address[1]
        self.ok("add", "via", "--ip", "127.0.0.1", "--port", str(port), "--key", str(self.key))
        self.ok("add", "target", "--ip", "127.0.0.1", "--port", str(port), "--key", str(self.key), "--jump", "via")
        r = self.ok("connect", "--via", "via", "target", input="hello")
        self.assertEqual(r.stdout, "hello")
        rec = self.records()[-1]
        self.assertIn("-N", rec["argv"])
        self.assertIn("LocalForward 127.0.0.1:", rec["config"])
        self.assertIn(f"{port}", rec["config"].split("LocalForward")[1])

    def test_doctor(self):
        env = self.env_with(PB_SSH=None)
        self.ok("init", env=env)
        self.assertTrue((self.t / INDEX).exists(), "pb init creates the index")
        self.add_web(env=env)
        r = self.ok("doctor", env=env)
        self.assertIn("OK", r.stdout.splitlines()[-1])
        kc = json.loads(self.kc.read_text())
        del kc["dev.patchbay.pb/web/ip"]
        self.kc.write_text(json.dumps(kc))
        r = self.pb("doctor", env=env)
        self.assertEqual(r.returncode, 1)
        self.assertIn("FAIL web/ip", r.stdout)

    def test_doctor_reports_missing_index_file(self):
        r = self.pb("doctor", env=self.env_with(PB_SSH=None))
        self.assertEqual(r.returncode, 1)
        self.assertIn("FAIL index file", r.stdout)

    def test_import_json(self):
        f = self.t / "import.json"
        f.write_text(json.dumps({"servers": [
            {"alias": "a1", "ip": IP_WEB, "ssh_key_path": str(self.key), "provider": "x"},
            {"alias": "a2", "ip": IP_EXIT, "ssh_pass": "p", "ssh_user": "ubuntu", "ssh_port": 2222, "jump": "a1",
             "panel_url": "https://panel.example.com", "panel_user": "login", "panel_pass": "secret"}]}))
        r = self.ok("import", "-f", str(f), "--dry-run")
        self.assert_no_ip(r.stdout)
        self.assertFalse((self.t / INDEX).exists())
        r = self.ok("import", "-f", str(f))
        self.assert_no_ip(r.stdout + r.stderr)
        index = json.loads(self.inventory())
        self.assertEqual([s["alias"] for s in index["servers"]], ["a1", "a2"])
        self.assertEqual(index["servers"][1]["auth"], "password")
        self.assertEqual(index["servers"][1]["ssh_port"], 2222)
        self.assertIn("skipped", self.ok("import", "-f", str(f)).stderr)
        self.assertEqual(index["servers"][1]["panel_url"], "https://panel.example.com")
        kc = json.loads(self.kc.read_text())
        self.assertEqual(base64.b64decode(kc["dev.patchbay.pb/a2/panel_user"]).decode(), "login")
        self.assertNotIn("panel.example.com", self.ok("import", "-f", str(f)).stdout)
        ls = self.ok("ls").stdout
        self.assertIn("panel.example.com", ls, "the panel address is visible in pb ls")
        self.assertNotIn("login", ls)

    def test_show_requires_reveal(self):
        self.add_web()
        r = self.ok("show", "web")
        self.assert_no_ip(r.stdout)
        self.assertIn("ip: present", r.stdout)
        r = self.ok("show", "web", "--field", "ip", "--reveal")
        self.assertEqual(r.stdout.strip(), IP_WEB)

    def test_rm_removes_keychain_items_and_password_file(self):
        self.ok("add", "pw", "--ip", IP_PW, "--password-stdin", input="p\n")
        self.ok("rotate-pass", "pw")
        password_file = self.t / "home" / "pb" / "passwords" / "pw.txt"
        self.assertTrue(password_file.exists())
        self.ok("rm", "pw", "-y")
        self.assertEqual(json.loads(self.kc.read_text()), {})
        self.assertEqual(json.loads(self.inventory())["servers"], [])
        self.assertFalse((self.t / "home" / "pb" / "keys" / "pw").exists())
        self.assertFalse(password_file.exists(), "pb rm removes the password file as well")

    def test_unset_and_set(self):
        self.ok("add", "pw", "--ip", IP_PW, "--password-stdin", input="p\n")
        self.ok("set", "pw", "ssh_key", input=Path(self.key).read_text())
        index = json.loads(self.inventory())
        self.assertEqual(index["servers"][0]["auth"], "key")
        self.ok("unset", "pw", "ssh_key")
        index = json.loads(self.inventory())
        self.assertEqual(index["servers"][0]["auth"], "password")
        r = self.pb("unset", "pw", "ssh_pass")
        self.assertNotEqual(r.returncode, 0)
        r = self.pb("unset", "pw", "ip")
        self.assertNotEqual(r.returncode, 0)

    def test_mv_moves_keychain_and_jump(self):
        self.ok("add", "web", "--ip", IP_WEB, "--role", "entry", "--password-stdin", input="p\n")
        self.ok("rotate-pass", "web")
        self.add_exit()
        r = self.ok("mv", "web", "gateway")
        self.assert_no_ip(r.stdout + r.stderr)
        kc = json.loads(self.kc.read_text())
        self.assertEqual([k for k in kc if k.startswith("dev.patchbay.pb/web/")], [])
        self.assertEqual(base64.b64decode(kc["dev.patchbay.pb/gateway/ssh_pass"]).decode(),
                         (self.t / "home" / "pb" / "passwords" / "gateway.txt").read_text().strip())
        self.assertFalse((self.t / "home" / "pb" / "passwords" / "web.txt").exists())
        index = json.loads(self.inventory())
        self.assertEqual([s["alias"] for s in index["servers"]], ["exit", "gateway"])
        self.assertEqual(index["servers"][0]["jump"], "gateway")
        self.assertIn("Host pb-gateway", self.generated())
        self.assertNotIn("pb-web", self.generated())
        r = self.pb("mv", "gateway", "exit")
        self.assertNotEqual(r.returncode, 0, "the target alias is taken")

    def test_agent_md(self):
        r = self.ok("agent-md")
        self.assertIn("pb ssh", r.stdout)
        self.assertIn("never invent", r.stdout)

    def test_rotate_pass(self):
        self.ok("add", "pw", "--ip", IP_PW, "--password-stdin", input="s3cret\n")
        r = self.ok("rotate-pass", "pw")
        path = self.t / "home" / "pb" / "passwords" / "pw.txt"
        self.assertEqual(oct(path.stat().st_mode & 0o777), "0o600")
        new = path.read_text()
        self.assertRegex(new, r"^[A-Za-z0-9]{32}\n$")
        self.assertNotIn(new.strip(), r.stdout + r.stderr)
        recs = self.records()
        self.assertEqual(len(recs), 2)
        self.assertIn("chpasswd", recs[0]["argv"][-1])
        self.assertEqual(recs[0]["stdin_sha256"], hashlib.sha256(new.encode()).hexdigest(),
                         "exactly the password from the file reached the server")
        self.assert_no_ip(" ".join(recs[0]["argv"]))
        self.assertEqual(recs[1]["argv"][-1], "true")
        kc = json.loads(self.kc.read_text())
        self.assertEqual(base64.b64decode(kc["dev.patchbay.pb/pw/ssh_pass"]).decode(), new.strip())
        index = json.loads(self.inventory())
        self.assertEqual(index["servers"][0]["auth"], "password")
        self.assertNotIn("PRIVATE KEY", self.kc.read_text())
        r = self.ok("askpass", "root@pb-pw's password: ")
        self.assertEqual(r.stdout, new.strip(), "askpass understands pb-<alias> (`ssh pb-<alias>`, Ansible)")

    def test_rotate_pass_requires_current_password(self):
        self.add_web()
        r = self.pb("rotate-pass", "web")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("ssh_pass", r.stderr)

    # --- index location, settings, language, version ---

    def test_default_index_lives_in_pb_home(self):
        env = self.env_with(PB_INVENTORY=None)
        self.add_web(env=env)
        self.assertTrue((self.t / "home" / "pb" / "servers.json").exists())
        self.assertFalse((self.t / INDEX).exists())

    def test_config_file_sets_inventory_and_language(self):
        env = self.env_with(PB_INVENTORY=None, PB_LANG=None)
        other = self.t / "elsewhere" / "servers.json"
        (self.t / "home" / "pb").mkdir()
        (self.t / "home" / "pb" / "config.json").write_text(
            json.dumps({"inventory": str(other), "lang": "ru"}), encoding="utf-8")
        self.assertIn("(пусто)", self.ok("ls", env=env).stdout)
        self.add_web(env=env)
        self.assertTrue(other.exists())
        self.assertEqual(json.loads(other.read_text())["servers"][0]["alias"], "web")

    def test_env_overrides_config_file(self):
        (self.t / "home" / "pb").mkdir()
        (self.t / "home" / "pb" / "config.json").write_text(json.dumps({"inventory": "/nonexistent/servers.json"}))
        self.add_web()
        self.assertTrue((self.t / INDEX).exists())

    def test_config_command(self):
        r = self.ok("config")
        self.assertIn("inventory: -", r.stdout)
        self.assertIn(f"index: {self.t / INDEX}", r.stdout)
        self.ok("config", "set", "inventory", "~/idx/servers.json")
        self.ok("config", "set", "lang", "ru")
        r = self.ok("config")
        self.assertIn("inventory: %s" % (self.t / "home" / "idx" / "servers.json"), r.stdout)
        self.assertIn("lang: ru", r.stdout)
        self.assertEqual(oct((self.t / "home" / "pb" / "config.json").stat().st_mode & 0o777), "0o600")
        r = self.pb("config", "set", "lang", "fr")
        self.assertNotEqual(r.returncode, 0)
        r = self.pb("config", "set", "bogus", "x")
        self.assertNotEqual(r.returncode, 0)

    def test_language_switch(self):
        self.add_web()
        self.add_exit()
        self.assertIn("cycle", self.pb("set", "web", "jump", "exit").stderr)
        self.assertIn("цикл", self.pb("set", "web", "jump", "exit", env=self.env_with(PB_LANG="ru")).stderr)
        r = self.pb("--help")
        self.assertIn("secrets stay in the Keychain", r.stdout)
        r = self.pb("--help", env=self.env_with(PB_LANG="ru"))
        self.assertIn("секреты в Keychain", r.stdout)

    def test_version(self):
        r = self.ok("--version")
        self.assertEqual(r.stdout.strip(), "pb " + (REPO / "VERSION").read_text().strip())

    def test_help_hides_the_commands_that_ssh_calls(self):
        r = self.ok("--help")
        for internal in ("connect", "askpass", "SUPPRESS"):
            self.assertNotIn(internal, r.stdout)
        self.assertEqual(self.pb("connect").returncode, 2)        # the command itself still works, with its own usage

    def test_set_rejects_a_key_with_a_passphrase(self):
        self.add_web()
        locked = Path(self.tmp.name) / "locked"
        subprocess.run(["ssh-keygen", "-t", "ed25519", "-N", "a passphrase", "-q", "-f", str(locked)], check=True)
        r = self.pb("set", "web", "ssh_key", input=locked.read_text())
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("passphrase", r.stderr)
        self.assertNotIn("PRIVATE KEY", r.stderr, "the key never comes back in the error")
        self.ok("set", "web", "ssh_key", input=self.key.read_text())


class MessagesTest(unittest.TestCase):
    """The Russian catalogue must cover exactly the messages the code uses, placeholder for placeholder."""

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_loader("pb_under_test", SourceFileLoader("pb_under_test", str(PB)))
        cls.pb = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.pb)
        tree = ast.parse(PB.read_text())
        cls.used = {node.args[0].value for node in ast.walk(tree)
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "t"
                    and node.args and isinstance(node.args[0], ast.Constant)}

    def test_every_message_is_translated_and_nothing_stale(self):
        self.assertEqual(sorted(self.used - set(self.pb._RU)), [], "messages without a Russian translation")
        self.assertEqual(sorted(set(self.pb._RU) - self.used), [], "translations without a message")

    def test_placeholders_match(self):
        for en, ru in self.pb._RU.items():
            if '{"' in en:
                continue                                         # literal braces of the import format hint
            self.assertEqual(placeholders(en), placeholders(ru), (en, ru))


if __name__ == "__main__":
    unittest.main()
