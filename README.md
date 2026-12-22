# ansible-collection-tools

Shared tools for developing, validating, signing and publishing Ansible collections.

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

Create an executable `~/.config/ansible/galaxy-token-client` with mode 700.
It must print only the Galaxy API token on one line and exit nonzero on
failure. Send prompts to the terminal and diagnostics to stderr.
For KeePassXC, use a dedicated entry separate from the Ansible Vault password.
Keep database paths, key files and the client outside the repository.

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
```

## Failure recovery

Release artifacts are retained if publication fails after confirmation.
Resume from the failed operation after verifying which remote operations
have already succeeded.
