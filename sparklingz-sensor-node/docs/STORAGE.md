# Sensor retention

RTC no-init RAM holds a CRC32-protected versioned structure. There are 22 groups
of nine samples (198 maximum, less when groups are partially sealed). The 95%
threshold or final group requests an early report. At saturation sampling
records missed readings and does not overwrite an unconfirmed sample. NVS
holds generation counter, provisioning, gain and changed configuration. Cold
boot or corrupt RTC starts a new generation and loses volatile samples.

A mesh queue entry is not a delivery attempt. The TX hook marks successful
start separately from TX-complete interrupt. Confirmed packets leave RAM.
Unattempted ones remain. Only attempted packets without authenticated receipts
are written to /szb<generation><packet> on LittleFS. Write a CRC-protected
temporary file, close, read back, rename and verify before releasing RTC.
A failed commit leaves the original in RAM. No routine measurement backup.
Retries never rewrite existing records. Scan on communication wake. Ignore
corrupt records. Remove expired records at scan after 86400 seconds from
each original sample time. Repack the remaining suffix with a distinct ID. After a reset defer until UTC sync and discard if trusted age cannot
be established. No timer wakes solely to erase Flash.

Disk records use local C++ layout and CRC, not the radio codec. Export before
layout changes. A failed rename can leave /sz.tmp. A later commit rewrites it.
Power loss before durable commit may lose RTC-only data. A filesystem without
space cannot accept more backlog. The master keeps separate journal records.

Each packet stores nine additional local monotonic timestamps outside the
18-byte radio sample. Backlog candidates are sorted oldest first after fresh
data. Mixed-age retries derive a suffix without updating Flash or extending
the expiry. The top four bits of packet ID indicate how many leading samples
were removed. Retain the original disk record until all have expired or the
suffix is confirmed. A cold boot with no time defers unknown-age records for
up to one day of uptime. Repeated resets or a node unable to report can delay
physical cleanup. No unsynchronized prior-boot record is retransmitted.
