"""Shared KeePassXC password lookup for the two local Ansible clients."""
import argparse
import configparser
import getpass
import os
from pathlib import Path
import stat
import subprocess
import sys
import warnings


class ClientError(Exception):
    pass


def settings(path, profile):
    cfg = configparser.ConfigParser(interpolation=None)
    try:
        with path.open(encoding="utf-8") as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or info.st_mode & 0o077):
                raise ClientError("Require a private, user-owned keepassxc.ini (chmod 600)")
            cfg.read_file(stream)
        db = Path(cfg["keepassxc"]["database"]).expanduser()
        key = Path(cfg["keepassxc"]["key_file"]).expanduser()
        slot = cfg["keepassxc"]["yubikey_slot"]
        entry = cfg[profile]["entry"]
        attribute = cfg[profile]["attribute"]
    except (configparser.Error, KeyError, OSError, UnicodeError, RuntimeError):
        raise ClientError("Check keepassxc.ini and its required fields") from None
    if slot not in ("1", "2") or not entry or not attribute:
        raise ClientError("Invalid slot, entry or attribute")
    if not all(p.is_absolute() and p.is_file() for p in (db, key)):
        raise ClientError("Check database and key file paths in keepassxc.ini")
    return db, key, slot, entry, attribute


def lookup(path, profile):
    db, key, slot, entry, attribute = settings(path, profile)
    devices = subprocess.run(["ykman", "list", "--serials"], capture_output=True,
                             check=True, timeout=15).stdout.splitlines()
    if len(devices) != 1 or not devices[0].isdigit():
        raise ClientError("Expected exactly one connected YubiKey with a serial number")
    cmd = ["keepassxc-cli", "show", "--key-file", str(key),
           "--yubikey", slot + ":" + devices[0].decode("ascii"),
           "--attributes", attribute, "--show-protected", str(db), entry]
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        password = getpass.getpass("KeePassXC master password: ")
    try:
        result = subprocess.run(cmd, input=(password + "\n").encode("utf-8"),
                                capture_output=True, timeout=120, check=True)
    finally:
        del password
    value = result.stdout.removesuffix(b"\n").removesuffix(b"\r")
    if not value.strip() or any(c in value for c in (b"\n", b"\r", b"\0")):
        raise ClientError("Expected one nonempty credential line")
    if profile == "galaxy" and value.split() != [value]:
        raise ClientError("Invalid Galaxy token")
    return value


def main(profile):
    parser = argparse.ArgumentParser(allow_abbrev=False)
    if profile == "vault":
        parser.add_argument("--vault-id", help="All labels use the configured Vault entry")
    parser.parse_args()
    if sys.stdout.isatty():
        sys.exit("Refusing to display a credential on the terminal")
    try:
        value = lookup(Path.home() / ".config/ansible/keepassxc.ini", profile)
    except ClientError as error:
        sys.exit(str(error))
    except (OSError, subprocess.SubprocessError, EOFError, getpass.GetPassWarning):
        sys.exit("Credential lookup failed. Check the terminal, YubiKey and KeePassXC.")
    sys.stdout.buffer.write(value + b"\n")
