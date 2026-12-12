#!/bin/bash
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
root=$(dirname "$here")
a="$root/sparklingz-sensor-node"
b="$root/sparklingz-master-node"
for file in docs/SPECIFICATION.md docs/original.sha256; do cmp "$a/$file" "$b/$file"; done
reference="$root/descon10-sparklingz"
if [[ -d "$root/meshtastic-firmware-master" ]]; then reference="$root"; fi
(cd "$reference" && sha256sum --quiet -c "$here/docs/original.sha256")
echo "Reference hashes and specification match"
if [[ ${1:-} == --baseline ]]; then
  diff -qr "$a/src" "$b/src"
  cmp "$a/platformio.ini" "$b/platformio.ini"
  exit
fi
common=src/modules/sparklingz/common
diff -ru "$a/$common" "$b/$common"
for p in "$a" "$b"; do
  (cd "$p" && bash tools/test-native.sh)
done
