# PC Doctor: "my internet isn't working", "there is no sound", "my PC is slow"

Status: built for Windows, Ubuntu and the simulated computer. The table and the test rules were written on 1 January 2027 before any code; the results are at the end.

Reflex looks for the cause, says what it found, offers one repair, does it only after a yes, and then looks again. It needs no internet and, for the usual sentences, no model. To see whether the internet works it contacts four places and sends nothing about you: `www.msftconnecttest.com` (the address Windows itself uses for this), `example.com`, and port 443 of `1.1.1.1` and `8.8.8.8`.

## What it can find

Each problem starts with the **symptom check**. If that passes, nothing is repaired. Otherwise the first line that applies is the cause. After a repair the **row check** decides whether the repair is kept or put back, and only the symptom check allows the word "fixed".

**Internet.** Symptom: a page loads the way programs load it (through the proxy, if one is set).

| Id | Cause | How it is seen | Repair (asks first) | Row check | Undo |
|---|---|---|---|---|---|
| I1 | The Wi-Fi is off | Radio off, and no adapter has the way out (judged by the default route, so a WSL or VPN adapter does not count) | Turn the Wi-Fi on | Radio on | Wi-Fi off |
| I2 | Not connected to a network | Radio on, no way out | None: which network is the person's choice | | |
| I3 | A proxy that does not answer | A page loads without the proxy and not through it | Turn the proxy off | Proxy off and a page loads | The same proxy on |
| I4 | Names are not found (DNS) | An address answers, a name does not resolve | None: restart the router | | |
| I5 | The network wants a sign-in | The test page comes back changed | Open the sign-in page; the person signs in | | |
| I6 | Connected, but nothing answers | No address answers | None: restart the router, or the provider has a fault | | |

A proxy script (`AutoConfigURL`) is only named, because Reflex cannot test it. "My internet is slow" is answered with: it is connected, the speed was not measured.

**Sound.** Reflex cannot hear, so there is no symptom check and it never says "fixed", only what it did ("unmuted"). It always names the device the sound goes to: with nothing else wrong, that is the usual reason.

| Id | Cause | Repair | Row check | Undo |
|---|---|---|---|---|
| S1 | No speaker or headphones | None | | |
| S2 | Muted | Unmute | Setting | Mute |
| S3 | Volume 0 to 4% | Volume 40% | Setting | Old volume |

**Slow.** Symptom: the whole processor at 85% or more in two samples, or less than 10% of the memory free, or the disk full. Power saving has no symptom: the answer is "balanced mode is on", not "fixed".

| Id | Cause | How it is seen | Repair | Row check | Undo |
|---|---|---|---|---|---|
| P1 | Power saving while plugged in | Setting | Balanced mode | Setting | Old mode |
| P2 | One program keeps the processor busy | It causes at least half of a load of 85% or more, in both samples | Close that program, named with its share | The load of the whole processor | No, and it says so |
| P3 | The memory is full | Less than 10% free | Close the program that uses most, named | Free memory | No, and it says so |
| P4 | The disk is full | Less than 5% or 10 GB free | None: names the biggest files; the trash frees nothing until it is emptied | | |

Never offered for closing: Reflex, the terminal or window it runs in, Ollama and its model process, and parts of the system.

## Rules of the test (fixed before the code)

1. **Every cause once** in the simulated computer: the right line of the table, and its repair or none.
2. **Controls, where any repair is wrong:** a healthy computer (each problem); a proxy that works; a network where only the proxy gets out; Wi-Fi off with a cable in use; a proxy script; volume at 20%; power saving on battery; a program at 30%; Ollama as the busiest program; a check that hangs or fails. Wi-Fi off while a WSL or VPN adapter is up has to give I1. A program somebody uses on purpose at 90% is named and never closed without a yes.
3. Nothing changes before the yes. The cause is read again after the yes: if it has gone, nothing is changed. After a no everything is as before.
4. If the row check fails, the repair is put back and called "did not help". If it passes and the symptom stays, the repair is kept and the next cause is looked for.
5. At most three repairs, and at most one that cannot be undone.
6. Closing a program is never approved by `-y`: nobody named that program in the request.
7. Undo brings back every setting it changed.
8. The same sentence with another fault the next day finds the other fault: only the check is learned. A no, or a cause without a repair, does not count against the learned request.
9. Ten ways to say each problem start the right check; ten sentences that only sound like it ("set the sound to 30%", "turn off the internet", "slow down the video") do not.
10. Each check has its own time limit. What could not be checked is reported as that and is never a cause. The whole look takes less than 2.5 s.
11. **The real checks are tested too, not only the table:** against a closed port on this computer as the proxy, a local page as the sign-in page, a name ending in `.invalid`, the address `192.0.2.1` that nobody has, and our own programs that keep the processor busy. Simulated and real checks are reported apart, with the number of wrong repairs next to the number of causes found.

Nothing is switched off on our own laptop for this. What can be tried there without harm (mute, power mode, a proxy with an automatic way back) is tried by hand when somebody is at the keyboard.

## Results (1 January 2027, Windows 11 and Ubuntu 26.04)

The tests are in `tests/test_pc_doctor.py`. To see that they test something, 15 lines of the code were broken on purpose, one at a time. 13 were noticed at once, and two new tests now catch the other two.

**Simulated computer.** All 13 causes are found, each with its own repair or none. In the 12 cases where nothing may be repaired, no repair is offered. With the Wi-Fi off, the whole way from the sentence to "Fixed" takes about 20 ms without the time of the answer; this is the time of Reflex itself, because the simulated checks take none.

**Real checks, harmless faults on this computer.** A closed port as the proxy, a sign-in page (two kinds), a name that does not exist and an address that nobody has each give the right cause. A proxy that is the only way out, one that refuses, a check that breaks and one that never ends lead to no repair. With nothing answering at all, the look ends after 2.2 s.

**A real repair.** 24 copies of our own small program kept all 24 threads of the laptop busy. Reflex named it ("uses 98% of the processor"), asked, closed it, looked again and said "Fixed", in 3.3 s and without a model.

**On the healthy laptop** the three looks take 0.1 s (internet), 0.1 s (sound) and 0.3 s (slow), and offer nothing.

**Real faults on Ubuntu 26.04.** A throw-away copy of our Ubuntu test system (WSL, without a desktop) got a simulated Wi-Fi card and a simulated router. Everything else was real: NetworkManager, the kernel's network, PipeWire, the power service, the programs. A script made one fault after the other and gave the yes only to the repair that belongs to it. One run each, a new Reflex each time, no model:

| Fault | What Reflex did | Time until the answer |
|---|---|---|
| Wi-Fi off (I1) | turned it on, waited for the network, "Fixed" | 4.3 s |
| Not connected to a network (I2) | said so | 0.04 s |
| A proxy that does not answer (I3) | turned it off, "Fixed" | 0.5 s |
| Names of websites are not found (I4) | said so | 2.2 s |
| A network that wants a sign-in (I5) | offered to open the page (the script said no) | 2.0 s |
| A router without internet (I6) | said so | 2.2 s |
| No speaker (S1) | said so | 0.03 s |
| Muted (S2), volume at 2% (S3) | unmuted it; set 40% | 0.06 s each |
| Power saving on the charger (P1) | switched to balanced | 1.0 s |
| One app uses the whole processor (P2) | closed it, "Fixed" | 2.7 s |
| The same program as a system service (P2) | named it, did not offer to close it | 0.9 s |

`reflex undo` brought the Wi-Fi switch, the proxy, mute and the power mode back. P3 (memory) and P4 (disk) were only tried on the simulated computer. In this test system a rule stood in for the person in front of the screen, who may switch the Wi-Fi without a password on an Ubuntu desktop.

The tests found one fault in our own code: after the yes, the safety check refused to close a program that the request had not named. It now also counts the offer that was agreed to.

**Not tested yet:** switching the Wi-Fi, the proxy, mute and the power mode through the PC Doctor on a real Windows computer; Ubuntu with a desktop and a real Wi-Fi card. The sentences in the tests are our own, so they do not show how often other people's words are understood.
