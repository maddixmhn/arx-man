#!/bin/sh
# Installs ARX Man for this user. No administrator rights and no extra packages: it needs only Python 3.11 or newer.
#   curl -fsSL https://raw.githubusercontent.com/maddixmhn/arx-man/main/install.sh | sh
set -eu
python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' || { echo "Python 3.11 or newer is needed." >&2; exit 1; }
base=${XDG_DATA_HOME:-$HOME/.local/share}; bin=$HOME/.local/bin; t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
curl -fsSL "https://github.com/maddixmhn/arx-man/archive/refs/${ARX_MAN_REF:-heads/main}.tar.gz" | tar xz -C "$t" --strip-components=1
mkdir -p "$bin" "$base/applications" "$base/arx-man"; rm -rf "$base/arx-man/arx_man"; cp -R "$t/arx_man" "$base/arx-man/"; install -m 755 "$t/arx-man" "$bin/arx-man"
echo folder > "$base/arx-man/.arx-install"
sed "s|^Exec=.*|Exec=$bin/arx-man|; s|^Icon=.*|Icon=$base/arx-man/arx_man/web/mark.svg|" "$t/arx-man.desktop" > "$base/applications/arx-man.desktop"
command -v ollama >/dev/null || echo "To run models on this computer, install Ollama too: https://ollama.com/download"
echo "Ready. Start it with: $bin/arx-man"
