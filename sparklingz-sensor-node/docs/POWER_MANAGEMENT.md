# Power and airtime

setup calls szBoot before power HAL, FS and radio setup. Timer wakes validate
RTC, use GPIO44 only during sampling, start the 10-bit conversion alongside ADC
work, depower the bus and return to deep sleep unless a report or join is due.
The radio uses upstream sleep on shutdown with NSS and RESET held high. Confirm
with a scope including power-up and USB reset. The ROM may drive UART0 on GPIO43.
No software-only test establishes zero parasitic current.

Defaults are 60 s sampling, 900 s reports, 25 s slots, 60 s ACK window. With SPARKLINGZ_BATTERY_DIVIDER=1 only, low
battery below 10 percent latches an urgent report and doubles intervals until
13 percent. Invalid battery or voltage below 3300 mV suppresses radio startup.
Adjust for actual chemistry. Percent is a linear estimate between 3200 and 4200 mV.

Each radio locks out transmission for 3660 seconds on lost duty history.
61 rolling minute bins use ESP RTC time independently of UTC synchronization.
A lock reserves the driver estimate plus 2 ms before startTransmit. Failed
starts conservatively retain charges. Only registered application TX IDs
can pass. Region EU_868 uses 869.4–869.65 MHz, upstream 10 percent ceiling.
Additional target 50 permille (180000 ms/hour) or less. Check local rules
and measured airtime before field use. Master must not lose power during
commissioning. An unknown history never grants a fresh airtime budget.
