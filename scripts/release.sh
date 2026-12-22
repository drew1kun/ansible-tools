#!/usr/bin/env bash

set +x
set -euo pipefail
umask 077

fail() {
    printf 'ERROR: %s\n' "$*" >&2
    exit 1
}

authenticate_galaxy() {
    local client="$HOME/.config/ansible/galaxy-token-client"
    [[ -x "$client" ]] || fail "Missing executable: $client"
    galaxy_token="$("$client")" || fail "Galaxy token client failed"
    [[ -n "$galaxy_token" && "$galaxy_token" != *[[:space:][:cntrl:]]* ]] \
        || fail "Expected one nonempty Galaxy token"

    # Verify Galaxy authentication:
    printf 'Authorization: Token %s\n' "$galaxy_token" \
        | curl -qfsS --max-time 15 -H @- \
            https://galaxy.ansible.com/api/_ui/v1/me/ \
        | jq -e '.username == "drew1kun"' >/dev/null \
        || fail "Galaxy authentication failed"

    echo "Galaxy authentication successful."
}

# Parse arguments:
check=false

case "$*" in
    --check-auth)
        authenticate_galaxy
        unset galaxy_token
        exit 0
        ;;
    --check) check=true ;;
    '') ;;
    *) fail "Usage: ansible-collection-release [--check | --check-auth]" ;;
esac

# Validate common dependencies:
for tool in python3 git yq ansible-galaxy; do
    command -v "$tool" >/dev/null || fail "Missing $tool"
done

# Resolve tools repository root through symlinks:
tools_root="$(python3 -c \
    'import pathlib,sys; print(pathlib.Path(sys.argv[1]).resolve().parents[1])' \
    "${BASH_SOURCE[0]}")"

validator="$tools_root/lib/validate_artifact.py"

[[ -r "$validator" ]] || fail "Missing $validator"

# Switch to collection repository root:
repo_root="$(git rev-parse --show-toplevel)"
cd "$repo_root"

[[ -f galaxy.yml ]] || fail "Run inside the target collection"

# Validate working tree:
if [[ -n "$(git status --porcelain)" ]]; then
    if "$check"; then
        echo "WARNING: Uncommitted changes detected." >&2
        echo "Validating committed HEAD only." >&2
    else
        fail "Commit or stash your changes first"
    fi
fi

if ! "$check"; then
    # Validate release dependencies:
    for tool in gh gpg vim tar curl jq; do
        command -v "$tool" >/dev/null || fail "Missing $tool"
    done

    # Configure interactive editors and GPG:
    export GIT_EDITOR=vim
    export GIT_SEQUENCE_EDITOR=vim
    GPG_TTY="$(tty)"
    export GPG_TTY

    # Validate signing configuration:
    signing_key="$(git config --get user.signingkey)" \
        || fail "Set user.signingkey"

    [[ -n "$signing_key" &&
       "$(git config --default openpgp --get gpg.format)" == openpgp ]] \
        || fail "Configure OpenPGP signing"

    gpg --list-secret-keys "$signing_key" >/dev/null

    # Validate GitHub authentication:
    gh auth status --hostname github.com >/dev/null

    gh_repo="$(gh repo view --json nameWithOwner --jq .nameWithOwner)"

    authenticate_galaxy

    # Fetch remote branches and tags:
    git fetch origin --tags

    # Capture remote dev commit before rewriting history:
    remote_dev="$(git rev-parse origin/dev)"

    # Ensure local dev contains all remote commits:
    git merge-base --is-ancestor "$remote_dev" dev \
        || fail "Local dev lacks remote commits"

    # Update main:
    git checkout main
    git merge --ff-only origin/main

    # Ensure main matches origin/main:
    [[ "$(git rev-parse main)" == "$(git rev-parse origin/main)" ]] \
        || fail "Unpublished main commits"

    # Switch to dev:
    git checkout dev
fi

# Read collection metadata from committed HEAD:
namespace="$(git show HEAD:galaxy.yml | yq -er '.namespace')"
collection="$(git show HEAD:galaxy.yml | yq -er '.name')"
version="$(git show HEAD:galaxy.yml | yq -er '.version')"

# Validate collection metadata:
[[ "$namespace" =~ ^[a-z0-9_]+$ &&
   "$collection" =~ ^[a-z0-9_]+$ ]] \
    || fail "Invalid namespace or name"

[[ "$version" =~ ^[0-9]+[.][0-9]+[.][0-9]+([-+][0-9A-Za-z.+-]+)?$ ]] \
    || fail "Invalid version"

tag="v$version"

if ! "$check"; then
    # Ensure release tag does not already exist:
    if git show-ref --verify --quiet "refs/tags/$tag"; then
        fail "Tag $tag already exists"
    fi

    # Ensure there are commits to release:
    [[ "$(git rev-list --count main..dev)" -gt 0 ]] \
        || fail "Nothing to release"

    # Squash development commits:
    # Leave the first commit as 'pick'
    # Change all subsequent commits to 'squash'
    # Edit the resulting commit message
    git rebase -i --force-rebase --gpg-sign main

    # Ensure rebase completed with exactly one release commit:
    [[ "$(git branch --show-current)" == dev &&
       "$(git rev-list --count main..dev)" == 1 ]] \
        || fail "Expected one squashed dev commit"

    # Verify release commit signature:
    git verify-commit HEAD
fi

# Prepare temporary release directory:
commit="$(git rev-parse HEAD)"
dir="$(mktemp -d)"
src="$dir/source"
archive="$dir/$namespace-$collection-$version.tar.gz"
sig="${archive%.tar.gz}.asc"
keep=false

# Clean up temporary worktree and release artifacts:
cleanup_release() {
    if [[ -d "$src" ]]; then
        git worktree remove "$src" || {
            echo "Inspect remaining worktree: $src" >&2
            return
        }
    fi

    if "$keep"; then
        echo "Retained release files: $dir" >&2
    else
        rm -f -- "$archive" "$sig" "$dir/MANIFEST.json"
        rmdir "$dir" || echo "Inspect remaining files: $dir" >&2
    fi
}

trap cleanup_release EXIT

# Create isolated worktree from release commit:
git worktree add --detach "$src" "$commit"

# Validate role README files:
for role in "$src"/roles/*/; do
    [[ -d "$role" ]] || continue

    [[ -s "${role}README.md" ]] \
        || fail "Missing role README: ${role#"$src"/}"
done

# Build collection:
ansible-galaxy collection build \
    "$src" \
    --output-path "$dir"

# Remove temporary worktree:
git worktree remove "$src"

# Validate packaged collection:
python3 "$validator" "$archive" \
    --expect "$namespace" "$collection" "$version"

# Exit after successful validation in check mode:
if "$check"; then
    exit 0
fi

# Extract collection manifest:
tar -Oxzf "$archive" MANIFEST.json > "$dir/MANIFEST.json"

# Sign collection manifest:
gpg \
    --armor \
    --detach-sign \
    --local-user "$signing_key" \
    --output "$sig" \
    "$dir/MANIFEST.json"

# Verify collection signature:
gpg --verify "$sig" "$dir/MANIFEST.json"

# Display release summary:
echo
echo "========== RELEASE SUMMARY =========="
echo "Collection: $namespace.$collection"
echo "Version:    $version"
echo "Tag:        $tag"
echo "Commit:     $commit"
echo "GitHub:     $gh_repo"
echo "Artifact:   ${archive##*/}"
echo "Signature:  ${sig##*/}"
echo "Remote:     $(git remote get-url --push origin)"
echo "====================================="
echo

# Confirm publication:
read -r -p "Push and publish release? [y/N] " answer

case "$answer" in
    y|Y|yes|YES) ;;
    *)
        echo "Cancelled. Rebased dev remains local."
        exit 1
        ;;
esac

# Ensure release source has not changed:
[[ "$(git rev-parse dev)" == "$commit" &&
   -z "$(git status --porcelain)" ]] \
    || fail "Source changed"

# Preserve release artifacts on subsequent failures:
keep=true

# Create and verify signed release tag:
git tag -s "$tag" "$commit" -m "Release $tag"
git verify-tag "$tag"

# Merge release commit into main:
git checkout main
git merge --ff-only "$commit"

[[ "$(git rev-parse main)" == "$commit" ]] \
    || fail "Unexpected main tip"

# Push branches and release tag atomically:
git push --atomic \
    --force-with-lease="refs/heads/dev:$remote_dev" \
    origin main dev "refs/tags/$tag"

# Switch back to dev:
git checkout dev

# Publish collection on Ansible Galaxy:
ANSIBLE_GALAXY_SERVER_RELEASE_GALAXY_TOKEN="$galaxy_token" \
    ansible-galaxy collection publish "$archive"

unset galaxy_token

# Create GitHub Release:
gh release create "$tag" \
    "$archive" \
    "$sig" \
    --repo "$gh_repo" \
    --verify-tag \
    --title "$tag" \
    --generate-notes

# Enable automatic cleanup after successful publication:
keep=false

echo "Successfully released $namespace.$collection $tag"
