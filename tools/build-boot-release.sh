#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
env_name=seeed-xiao-s3
for role in master sensor; do
    (
        cd "$root/sparklingz-$role-node"
        # Clean avoids accidentally picking up an old app from this environment.
        pio run -e "$env_name" -t clean
        pio run -e "$env_name"
        build=".pio/build/$env_name"
        shopt -s nullglob
        apps=()
        for f in "$build"/firmware-*.bin; do
            [[ "$f" == *.factory.bin ]] || apps+=("$f")
        done
        if (( ${#apps[@]} != 1 )); then
            printf 'Expected exactly one app image in %s, found %s\n' "$build" "${#apps[@]}" >&2
            exit 1
        fi
        mkdir -p release-boot-fix
        out="release-boot-fix/sparklingz-$role.app.bin"
        cp -- "${apps[0]}" "$out"
        python -m esptool --chip esp32s3 image_info "$out" > release-boot-fix/image-info.txt
        (cd release-boot-fix && sha256sum "sparklingz-$role.app.bin" image-info.txt > SHA256SUMS)
    )
done
