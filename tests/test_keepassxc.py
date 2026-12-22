import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))
import keepassxc as client


class Clients(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        env = patch.dict(os.environ, HOME=str(home))
        env.start()
        self.addCleanup(env.stop)
        (home / "private").mkdir()
        for name in ("example.key", "example.kdbx"):
            (home / "private" / name).touch()
        self.cfg = home / ".config/ansible/keepassxc.ini"
        self.cfg.parent.mkdir(parents=True)
        self.cfg.write_bytes((ROOT / "examples/keepassxc.ini.example").read_bytes())
        self.cfg.chmod(0o600)
        prompt = patch.object(client.getpass, "getpass", return_value="dummy master")
        self.prompt = prompt.start()
        self.addCleanup(prompt.stop)
        runner = patch.object(client.subprocess, "run")
        self.run = runner.start()
        self.addCleanup(runner.stop)

    def test_profiles(self):
        for name in ("vault", "galaxy"):
            self.run.side_effect = [Mock(stdout=b"123\n"), Mock(stdout=b"dummy\n")]
            self.assertEqual(client.lookup(self.cfg, name), b"dummy")
            call = self.run.call_args
            self.assertEqual(call.args[0][-1], "Automation/" + name.title())
            self.assertIn("2:123", call.args[0])
            self.assertNotIn("dummy master", call.args[0])
            self.assertEqual(call.kwargs["input"], b"dummy master\n")

    def test_bad_devices(self):
        for output in (b"", b"123\n456\n", b"unknown"):
            self.run.return_value = Mock(stdout=output)
            with self.assertRaises(client.ClientError):
                client.lookup(self.cfg, "vault")
        self.prompt.assert_not_called()

    def test_bad_values(self):
        for value in (b"", b"   ", b"one\ntwo\n", b"a b", b"bad\x00"):
            self.run.side_effect = [Mock(stdout=b"123"), Mock(stdout=value)]
            with self.assertRaises(client.ClientError):
                client.lookup(self.cfg, "galaxy")

    def test_permissions(self):
        self.cfg.chmod(0o644)
        with self.assertRaises(client.ClientError):
            client.lookup(self.cfg, "vault")
        self.run.assert_not_called()

    def test_symlinks_and_vault_id(self):
        self.cfg.unlink()
        for name, args in (("vault-pass-client", ["--vault-id", "default"]),
                           ("galaxy-token-client", [])):
            link = self.cfg.parent / name
            link.symlink_to(ROOT / "scripts" / name)
            result = subprocess.Popen([str(link), *args], stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE)
            out, err = result.communicate(timeout=10)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(out, b"")
            self.assertIn(b"keepassxc.ini", err)


if __name__ == "__main__":
    unittest.main()
