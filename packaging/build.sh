set -euo pipefail
version=$(./arx-man --version)
[[ "$version" =~ ^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ && "$GITHUB_REF_NAME" == "v$version" ]]
mkdir dist
cp "packaging/$version.md" dist/release.txt
curl -fsSL --retry 3 https://github.com/goreleaser/nfpm/releases/download/v2.49.2/nfpm_2.49.2_amd64.deb -o tool.deb
echo 'e0bdebb4da741c4aa36a807543769fef350f0c9c444e4838b57477162af75456  tool.deb' | sha256sum -c -
dpkg-deb -x tool.deb tool
find arx_man -name '*.pyc' -delete
tar czf dist/arx-man.tar.gz arx_man
for kind in deb rpm archlinux; do
  dep='python3 (>= 3.11)'
  ext=$kind
  if [[ $kind == rpm ]]; then dep='python3 >= 3.11'; fi
  if [[ $kind == archlinux ]]; then dep='python>=3.11'; ext=pkg.tar.zst; fi
  echo "$kind" > kind
  cat > nfpm.yaml <<YAML
name: arx-man
arch: all
version: "$version"
description: Local desktop assistant
maintainer: ARX
license: MIT
depends: ["$dep"]
contents:
  - {src: arx-man, dst: /usr/bin/arx-man}
  - {src: arx_man, dst: /usr/share/arx-man/arx_man, type: tree}
  - {src: kind, dst: /usr/share/arx-man/.arx-install}
  - {src: arx-man.desktop, dst: /usr/share/applications/arx-man.desktop}
  - {src: arx_man/web/mark.svg, dst: /usr/share/icons/hicolor/scalable/apps/arx-man.svg}
YAML
  tool/usr/bin/nfpm package -p "$kind" -t "dist/arx-man.$ext"
done
verify() {
  docker run --rm -v "$PWD/dist:/packages:ro" -e EXPECTED="$version" "$1" sh -ec "$2"' && test "$(arx-man --version)" = "$EXPECTED"'
}
verify debian:bookworm 'apt-get update && apt-get install -y /packages/*.deb'
verify fedora:latest 'dnf install -y /packages/*.rpm'
verify archlinux:base 'pacman -Syu --noconfirm python && pacman -U --noconfirm /packages/*.zst'
cd dist
sha256sum arx-man* > SHA256SUMS
