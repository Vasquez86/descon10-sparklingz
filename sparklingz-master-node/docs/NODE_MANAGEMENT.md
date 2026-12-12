# Gateway management

A 32-entry NVS registry binds each sensor node number to an individual HMAC
key. Enrolment requires USB authorization first. Joined devices may rejoin
without opening enrollment. Slot i starts at 5 + 25i seconds on the 900-second
grid, with duration 25 s. Longer reporting periods must be multiples of 900.
The capacity check uses driver airtime estimates for 125-byte ACK and 230-byte
data frames plus scheduling margin. It is an admission estimate, not a guarantee
in interference or backlog. The physical TX gate is authoritative.

Intervals and windows are seconds. Samples must be at least 10 s apart, with
at most 90 scheduled samples per report and subject to slot fit. ACK window
60–300, threshold 0–100, critical voltage 2800–4200, duty 1–50 permille.
For example, use !SET_GLOBAL_CONFIG 60 900 60 10 3300 50.
The global command applies to current non-overridden nodes sequentially, not
as a fleet transaction. Re-read each config after an error. New nodes start
with defaults. Updated versions travel in authenticated receipt frames.

Each /szj record is keyed by node, generation and sample. The file is closed,
CRC checked, renamed and checked again before positive receipt. An interrupted
packet may leave individually valid rows. Duplicate receipt checks existing
bytes. After host confirmation /szh bitmap files remember exported sample IDs
in groups of 256. No automatic compaction across generations. Reserve 32 KiB
free for metadata. If exhausted, drain to the host. Never format to recover
a pending journal. The host should keep its own durable deduplication index.
