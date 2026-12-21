# ansible-collection-tools

Shared tools for developing and releasing Ansible collections.

## Dependencies

- `yq`
- `ansible-galaxy`
- `git`
- `gpg`
- `gh`

## Installation

From the repository root:

```bash
chmod +x scripts/release.sh

mkdir -p ~/.local/bin

ln -s "$(pwd)/scripts/release.sh" \
    ~/.local/bin/ansible-collection-release
```

Ensure `~/.local/bin` is in your `PATH`.

## Usage

From the target Ansible collection repository, after committing all changes
and incrementing the version in `galaxy.yml` on the `dev` branch:

```bash
ansible-collection-release
```

The script builds, signs and publishes the collection to Ansible Galaxy
and GitHub Releases.

Requires `main` and `dev` branches, configured GPG signing, and authenticated
GitHub CLI and Ansible Galaxy.
