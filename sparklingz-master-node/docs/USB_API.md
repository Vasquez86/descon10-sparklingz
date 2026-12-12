# Native USB CDC v1

Use the native USB connector and a local trusted terminal, 115200 baud, LF.
Maximum 255 characters before LF. Sparklingz owns the USB stream in this
profile. The standard Meshtastic phone serial parser is not active.
Send one command per line starting with !. Ignore unrelated boot diagnostics.
The master emits @SZ records followed by @SZ OK or @SZ ERROR. Numeric operands
are decimal. Keys are exactly 64 hexadecimal characters. Never log provisioning
commands. USB has local administrative access. Do not expose it over the network.

| Command | Result or action |
|---|---|
| !GET_PROTOCOL_VERSION | VERSION 1 |
| !GET_MASTER_STATUS | STATUS masterId utc armed usedBytes totalBytes |
| !GET_DUTY_CYCLE | AVAILABLE milliseconds of remaining operational budget |
| !PROVISION channelKey | Set a new master's private key then restart |
| !SET_MASTER_TIME unixSeconds | Required after every master restart, UTC 2023–2099 |
| !ENABLE_COMMISSIONING | Allow enrollment for 4500 seconds |
| !DISABLE_COMMISSIONING | Close enrollment |
| !ADD_NODE id nodeKey | Authorize one new sensor with a unique key while enrollment is open |
| !GET_NODES | NODE id joined firmware lastSeen lastSuccess received duplicates packets missing mV percent configVersion |
| !GET_NODE_CONFIG id | CONFIG id version sampleEpoch sampleInterval reportEpoch reportInterval offset duration ackWindow lowPercent criticalMv dutyPermille |
| !SET_NODE_CONFIG id sampleInterval reportInterval ackWindow lowPercent criticalMv dutyPermille | Set individual override |
| !SET_GLOBAL_CONFIG sampleInterval reportInterval ackWindow lowPercent criticalMv dutyPermille | Change registered nodes without individual overrides |
| !GET_PENDING_SAMPLES | One SAMPLE row per journal record |
| !ACK_HOST_STORAGE nodeId generationId sampleId | Mark exact sample exported then release its row |

SAMPLE fields are nodeId generationId sampleId timestamp capacitiveRaw
resistiveRaw temperatureCentiDegrees batteryMillivolts batteryPercentage
statusFlags RSSI SNR masterReceptionTimestamp. Use the first three as a unique
key. Only issue ACK_HOST_STORAGE after durable host commit. A zero UTC timestamp
means time is unknown. Records from multiple packets may be interleaved.
After an incomplete export query again and deduplicate. Host commands are text,
radio frames are binary. Keep the terminal attached during a large export.
