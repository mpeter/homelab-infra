#!/usr/bin/env bash
set -euo pipefail
umask 077

for tool in gpg gpgconf openssl tar cmp; do
  command -v "$tool" >/dev/null || { printf 'Missing required tool: %s\n' "$tool" >&2; exit 1; }
done

scratch_parent="${XDG_CACHE_HOME:-$HOME/.cache}/agent-scratch"
mkdir -p "$scratch_parent"
work=$(mktemp -d "$scratch_parent/network-config-envelope.XXXXXX")
mkdir -m 700 "$work/gnupg" "$work/source" "$work/copy"
cleanup() {
  local status=$?
  gpgconf --homedir "$work/gnupg" --kill all || status=1
  command rm -rf -- "$work" || status=1
  exit "$status"
}
trap cleanup EXIT

printf 'synthetic running configuration\n' > "$work/source/brocade-running.txt"
printf 'synthetic startup configuration\n' > "$work/source/brocade-startup.txt"
openssl rand 256 > "$work/source/unifi-synthetic.bin"
tar -C "$work/source" -czf "$work/source.tar.gz" .
key=$(openssl rand -base64 48)
wrong_key=$(openssl rand -base64 48)

exec 3<<< "$key"
gpg --homedir "$work/gnupg" --batch --no-tty --pinentry-mode loopback \
  --passphrase-fd 3 --symmetric --cipher-algo AES256 \
  --output "$work/envelope.gpg" "$work/source.tar.gz" 2> "$work/encrypt.log"
exec 3<&-
[[ -s $work/envelope.gpg ]]
if cmp -s "$work/source.tar.gz" "$work/envelope.gpg"; then
  printf 'FAIL: envelope equals plaintext\n' >&2
  exit 1
fi
command cp -- "$work/envelope.gpg" "$work/copy/envelope.gpg"
cmp -- "$work/envelope.gpg" "$work/copy/envelope.gpg"

exec 3<<< "$key"
gpg --homedir "$work/gnupg" --batch --no-tty --pinentry-mode loopback \
  --passphrase-fd 3 --decrypt "$work/copy/envelope.gpg" \
  > "$work/restored.tar.gz" 2> "$work/decrypt.log"
exec 3<&-
cmp -- "$work/source.tar.gz" "$work/restored.tar.gz"
mkdir "$work/restored"
tar -C "$work/restored" -xzf "$work/restored.tar.gz"
for member in brocade-running.txt brocade-startup.txt unifi-synthetic.bin; do
  cmp -- "$work/source/$member" "$work/restored/$member"
done

exec 3<<< "$wrong_key"
if gpg --homedir "$work/gnupg" --batch --no-tty --pinentry-mode loopback \
  --passphrase-fd 3 --decrypt "$work/envelope.gpg" \
  > "$work/wrong-key.out" 2> "$work/wrong-key.log"; then
  printf 'FAIL: wrong key accepted\n' >&2
  exit 1
fi
exec 3<&-
[[ ! -s $work/wrong-key.out ]]

# Retain a valid encrypted packet prefix but remove its final integrity bytes.
size=$(stat -c %s "$work/envelope.gpg")
head -c "$((size - 16))" "$work/envelope.gpg" > "$work/truncated.gpg"
exec 3<<< "$key"
if gpg --homedir "$work/gnupg" --batch --no-tty --pinentry-mode loopback \
  --passphrase-fd 3 --decrypt "$work/truncated.gpg" \
  > "$work/truncated.out" 2> "$work/truncated.log"; then
  printf 'FAIL: damaged envelope accepted\n' >&2
  exit 1
fi
exec 3<&-
unset key wrong_key

printf 'PASS: synthetic encrypted envelope, byte-identical local copy, exact decryption, wrong-key and damaged-file rejection\n'
printf 'No live configuration capture, device restore, independent receiver, or recovery-key custody tested.\n'
