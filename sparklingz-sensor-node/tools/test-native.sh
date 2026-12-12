#!/bin/bash
set -eu
out=$(mktemp)
trap 'rm -f "$out"' EXIT
g++ -std=c++17 -Wall -Wextra -Werror -Isrc/modules/sparklingz/common test/sparklingz/*.cpp -lcrypto -o "$out"
"$out"
g++ -std=c++17 -Wall -Wextra -Werror -Itest/host -Isrc/modules/sparklingz/sensor test/host/board.cpp -o "$out"
"$out"

g++ -DSPARKLINGZ_BATTERY_DIVIDER=1 -std=c++17 -Wall -Wextra -Werror -Itest/host -Isrc/modules/sparklingz/sensor test/host/board.cpp -o "$out"
"$out"
