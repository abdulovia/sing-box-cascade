#!/bin/sh
# Installs pb, pb-askpass and cascade-agent into a bin directory (default ~/.local/bin), then runs `pb init`.
# Copies, not symlinks: run it again after an update. Override the directory with PB_INSTALL_DIR.
set -eu
cd "$(dirname "$0")"
PREFIX="${PB_INSTALL_DIR:-$HOME/.local/bin}"
mkdir -p "$PREFIX"
for f in pb pb-askpass cascade-agent; do
    install -m 0755 "bin/$f" "$PREFIX/$f"
done
echo "installed into $PREFIX: pb, pb-askpass, cascade-agent (version $(cat VERSION))"
case ":$PATH:" in
    *":$PREFIX:"*) ;;
    *) cat <<EOF
note: $PREFIX is not in your PATH yet. Add this line to ~/.zshrc and open a new terminal:
  export PATH="$PREFIX:\$PATH"
(The make targets of this repository find pb without it.)
EOF
    ;;
esac
if [ "$(uname)" != "Darwin" ] && [ -z "${PB_SECURITY_BIN:-}" ]; then
    echo "note: pb needs the macOS Keychain (/usr/bin/security); on another system set PB_SECURITY_BIN."
    exit 0
fi
"$PREFIX/pb" init
"$PREFIX/pb" doctor || true
