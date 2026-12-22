# ansible-tools

Shared tools for Ansible collection development, validation, signing, publishing and credential management.

## Dependencies

- Bash
- Python 3.9+ (standard library only)
- Git
- GnuPG
- Ansible Galaxy CLI
- GitHub CLI (`gh`)
- `yq` (Mike Farah)
- `jq`
- `curl`
- `tar`
- Vim
- Local Galaxy token client (for example, KeePassXC CLI and YubiKey Manager)

## Installation

From the repository root:

```bash
chmod +x scripts/release.sh

mkdir -p ~/.local/bin

ln -s "$(pwd)/scripts/release.sh" \
    ~/.local/bin/ansible-collection-release
```

Ensure `~/.local/bin` is in your `PATH`.

## Configuration

Configure Git with an OpenPGP signing key and authenticate GitHub CLI.

Create an executable `~/.config/ansible/galaxy-token-client`.
Use mode 700 for standalone private clients or symlink to the
repository-managed client described below.
It must print only the Galaxy API token on one line and exit nonzero on
failure. Send prompts to the terminal and diagnostics to stderr.
For KeePassXC, use a dedicated entry separate from the Ansible Vault password.
Keep personal configuration, database paths, key files and credentials outside the repository.

Test Galaxy authentication from any directory without building or publishing:

```bash
ansible-collection-release --check-auth
```

Configure `ansible.cfg` in each collection repository:

```ini
[galaxy]
server_list = release_galaxy

[galaxy_server.release_galaxy]
url = https://galaxy.ansible.com/
```

Do not store API tokens in `ansible.cfg`.

## Optional KeePassXC clients

Use Python 3.9+, `keepassxc-cli` and `ykman`. Both clients prompt on the
terminal and require exactly one connected YubiKey with challenge-response
configured for the database. They refuse to print credentials to a terminal.
All Vault IDs use the single configured Vault entry.

From a reviewed checkout, create the local config once:

```bash
mkdir -p ~/.config/ansible
chmod 700 ~/.config/ansible
(umask 077 && set -C && cat examples/keepassxc.ini.example > ~/.config/ansible/keepassxc.ini)
```

Edit the paths, slot and entries. Keep the config user-owned with mode 600.
Keep secrets in KeePassXC. Each selected attribute must contain a single line.
Use distinct entries for Galaxy and Vault.

Back up existing clients before installing. These commands refuse to replace files:

```bash
ln -s "$PWD/scripts/vault-pass-client" ~/.config/ansible/vault-pass-client
ln -s "$PWD/scripts/galaxy-token-client" ~/.config/ansible/galaxy-token-client
```

The links run code from this checkout. Review changes before updating it.
Use `vault_password_file = ~/.config/ansible/vault-pass-client` under
`[defaults]` in Ansible configuration. Test with `ansible-collection-release
--check-auth` and decrypt a known Vault file with output redirected to /dev/null.

## Usage

Run from the target Ansible collection repository.

### Validate

```bash
ansible-collection-release --check
```

Builds and validates committed HEAD in an isolated Git worktree without
rebasing, signing or publishing. Uncommitted changes are ignored.

### Release

Commit all changes, including the version increment in `galaxy.yml`,
on the `dev` branch, then run:

```bash
ansible-collection-release
```

The script performs the following operations:

- Verifies GitHub and Galaxy authentication.
- Interactively rebases and squashes development commits.
- Builds the collection in an isolated Git worktree.
- Validates the collection artifact.
- Signs and verifies `MANIFEST.json`.
- Requests publication confirmation.
- Creates and verifies a signed Git tag.
- Pushes both branches and the release tag atomically.
- Publishes the collection to Ansible Galaxy.
- Creates a GitHub Release with the collection tarball and detached signature.

Requires local and remote `main` and `dev` branches. The `dev` branch
must permit history rewriting.

### Standalone artifact validation

From the tools repository:

```bash
python3 lib/validate_artifact.py path/to/collection.tar.gz
```

Checks for forbidden files, local configuration, potential credentials,
unsafe archive entries and missing README files.

## Tests

```bash
bash -n scripts/release.sh
python3 tests/test_validator.py
python3 tests/test_keepassxc.py
```

## Failure recovery

Release artifacts are retained if publication fails after confirmation.
Resume from the failed operation after verifying which remote operations
have already succeeded.
