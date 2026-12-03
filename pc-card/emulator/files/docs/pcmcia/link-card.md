# The Newton Link Card (a simulated PC card with registers)

A proof, in the host build, of the software side of the newton-hw project's
card (an RP2354B and Wi-Fi behind an FPGA bus slave on a PC Card bus: D0-D7
and A0-A9 only): the Newton recognises such a card, a driver talks to its registers,
and a page is fetched through it.  Nothing here has touched hardware.

| Piece | File |
|---|---|
| The register contract (the firmware's too) and the model's interface | `src/hal/host/HostLinkCard.h` |
| The model: registers, the CIS, a stand-in for the firmware (ECHO, HTTP GET over the host's sockets) | `src/hal/host/HostLinkCard.cpp` |
| Routing: which card a bus access belongs to | `HostCardLinkWindow` (`HostCard.cpp`), the four `CardBus*` functions (`HostATA.cpp`) |
| The Newton side: `TLinkCardHandler` and the driver's three calls | `src/pcmcia/LinkCard.h`, `.cpp` |
| For scripts: `LinkCardSend`, `LinkCardStatus`, `LinkCardReceive` | `src/host/HostCards.cpp` |
| Demo and ctest `host.NewtonLinkCard` | `src/host/demo/link-card.ns` |

## Running it

    python tools/host/httpserve.py --dir src/host/demo/www --port 0 -- \
        build/host/host/newton --headless 120 --script src/host/demo/link-card.ns
    ctest --test-dir build/host -R NewtonLinkCard --output-on-failure

`newton --card link:` starts with the card in socket 0; a script puts it in
with `HostInsertCard(0, "link:")` (there is no image file: the model is the
card).  Then

    LinkCardSend(0, 'get, "http://127.0.0.1:8000/story.txt");   // or 'echo
    LinkCardStatus(0)       // {busy, ready, more, error, result, interrupts}; nil with no card
    LinkCardReceive(0)      // the current chunk, a binary; asks for the next if there is more

A script waits for `ready` (or `error`) between chunks; reading the status
is what gives the model's firmware its turn.

## What the host models of a PC card

Established by reading `src/hal/host/` (`HostCard.cpp`, `HostCardSocket.cpp`,
`HostATA.cpp`) and `src/hal/CardBus.h`.

| | Modelled | Not modelled |
|---|---|---|
| Attribute memory | Host memory holding the CIS (CIS byte i at card address 2i, window offset `a ^ 3`); read directly by the parser.  Register side effects only where a driver goes through `CardBus*`: an ATA card's 0x200-0x20F, the Link Card's whole 1 KB | Wrapping at the card's decoded size (the Link Card's CIS is repeated every 1 KB by hand; other cards have 256 KB) |
| Common memory | Host memory (a flash card's chips through `HostCardFlashWrite`/`Erase`); a register window for ATA (2 KB) and the Link Card (1 KB) through `CardBus*` | Anything a ROM routine reads with a plain load (`ValidateCIS`'s first four bytes) sees the window's backing memory, not the model (the Link Card's is filled with what the unconfigured card reads: the ID at even addresses, FF elsewhere) |
| I/O space | - | All of it: `IOBaseAddr()` is 0, `IsIOInteface()` false, `SelectIOInterface()` empty (`HostCardSocket.cpp:156,289,423`).  The ATA model is a CompactFlash card in memory mode |
| READY / IREQ# | One pin: high unless a model holds it low (`GetPCPins`, `HostCardSocket.cpp:301`); `HostCardSocketIREQ` makes the socket's IREQ interrupt pending, delivered to the proc a handler registered | READY as "busy after reset": a card is ready at once |
| WAIT# | - | Not at all; the speeds the card server sets are discarded (`SetAttributeMemSpeed` etc. are empty, `HostCardSocket.cpp:425-427`) |
| 8/16-bit lanes | `CardBusReadByte`/`WriteByte` one card byte; `CardBusReadWord`/`WriteWord` an ARM `ldr`/`str` of the aligned 32-bit word, taken as ONE 16-bit cycle of a data port (D0-D7 the byte at the higher window offset).  The Link Card has no word port: a word access in its window is plain memory | CE1#/CE2#, what the other sixteen bits of the ARM's word do on the real bus |
| Configuration registers | COR, CSR (and ATA's pin replacement and socket-copy) when written through `CardBus*`; the Link Card's COR holds its soft reset and keeps LevIREQ | Pulse interrupt mode (the Link Card's interrupt is a level whatever COR bit 6 says), IOIS8, power-down |
| Power, reset | Counted (`VccOn`/`VccOff`); the model starts afresh when a card goes in | `PCMCIAReset()` is empty: RESET is not a signal the model sees; voltages and rise times are answers, not behaviour |

So: the host exposes PCMCIA well enough for a card whose registers have side
effects **in common memory, driven by a driver that goes through
`hal/CardBus.h`**.  The extension needed was a second pair of "whose window
is this address in" branches beside the ATA ones - no new interface.

## The register contract

`src/hal/host/HostLinkCard.h` is the contract (one comment, with the enum
both sides compile against).  The real card has eight data lines (D0-D7, an
FPGA bus slave), so everything is at an **even** card address, in common
memory as in attribute memory - the even byte is the one on D0-D7 whether
the host makes a word cycle (CE1# and CE2#) or a byte cycle (CE1# alone) -
and every access is a byte access.  Register r is at card address 2r.  In
short, card addresses:

Attribute memory: the CIS at even addresses 0x000-0x3EE (504 bytes at most;
the model's is 59: DEVICE, VERS_1 "newton-hw"/"Link Card", MANFID
0x4E48/0x4C43 - placeholders - FUNCID network, CONFIG, one CFTABLE_ENTRY,
NO_LINK, END); COR at 0x3F0 and CSR at 0x3F2 (bit 1: interrupt pending),
there only: 0x3F4-0x3FE read 0.  COR's index 1 turns the registers on; bit 6
(LevIREQ) is kept and read back; bit 7 (SRESET) is *held* - the card is
reset (index 0, interrupt cleared, queues empty, STATUS 0) for as long as it
is set, and the write that clears it only releases the card: its index is
not taken.  The driver writes 0x41.

Common memory, 0x00-0x1F only (odd addresses and everything above read 0xFF
and ignore writes):

| r | Address | | |
|---|---|---|---|
| 0-3 | 0x00, 0x02, 0x04, 0x06 | R | ID `N L C 1`; answers before configuration, no side effects (see below) |
| 4 | 0x08 | R / W | STATUS (0x80 BUSY, 0x40 READY, 0x02 MORE, 0x01 ERROR) / COMMAND (0x01 BEGIN, 0x02 NEXT, 0x10 ECHO, 0x20 HTTP GET) |
| 5 | 0x0A | R / W | IRQ: bit 0 pending / acknowledge, bit 7 enable |
| 6, 7 | 0x0C, 0x0E | R / W | LENGTH low, high: bytes of the current chunk still in the data port / the request's length |
| 8 | 0x10 | RW | DATA: one byte for each access.  **There is no 16-bit data port** (the first contract had one: a word access moving two bytes); the driver's and the scripts' `words` argument went with it |
| 12, 13 | 0x18, 0x1A | R | RESULT low, high |

Before configuration only ID answers: other registers read 0, writes are
ignored, a DATA read takes nothing.  BEGIN is immediate (both queues
emptied, STATUS 0, never BUSY); any other command written while BUSY is
ignored; a command that is taken sets STATUS to exactly BUSY and throws away
the unread answer bytes.  A request is BEGIN, data, LENGTH, command (1024
bytes at most); an answer is READY (and the interrupt), LENGTH bytes of DATA
(a chunk is 2048 at most), NEXT while MORE.

## What the Newton does to a card, and how each fact was found

All of this is read from the reconstruction (whose functions cite the ROM
addresses they were taken from) and, where it says "run", seen in
`host.NewtonLinkCard`.  None of it has been measured on an eMate, and the
eMate's ROM is not the MP2x00 US image this tree reconstructs.

1. **Insertion.** The card-detect interrupt; 20 ms later the pins are read
   (`CardServer.cpp:47,1023`).  Both CD pins low: `SelectCardCISPower`
   (`:742`) picks 5 V when both voltage-sense pins are high (open) - a card
   that grounds either is read at 3.3 V or refused - and sets the attribute memory speed
   to 300 ns (600 ns at 3.3 V).  Then `VccOn`, `PCMCIAReset()`, and a first
   look at READY 100 ms later (`:1131-1139`).
2. **READY.** Polled every 100 ms, fifty times; after five seconds the CIS
   is read anyway (`:1360-1378`).  A card that boots a microcontroller must
   hold READY low until it can answer attribute memory, and be up within
   five seconds.
3. **The CIS.** `ValidateCIS` first reads common memory bytes 0-3 with
   plain loads (`PCMCIA20Parser.cpp:1148`: 03 03 01 01 there and in
   attribute memory means a mirrored CIS; the Link Card's read FF 4C FF 4E in window order - card
   bytes 3, 2, 1, 0: FF at the odd addresses, the ID at the even ones - seen
   once with a print in `HostCardInsert`), then attribute memory a byte at
   a time at even card addresses, the first tuple wanted to be CISTPL_DEVICE
   with a non-zero link (`:1157-1167`).  Each tuple is read as 0x100 bytes
   whatever its length (`GetTuple`, `:233`), so reads run up to 510
   card addresses past the last tuple's start - with a long CIS, into the
   configuration registers and round the 1 KB wrap: reading those must be
   harmless.  On the machine each attribute read is followed
   by a short spin (`CardCISIterator.cpp:18-24`).
4. **Speeds.** `SetPCMCIAWaitStates` (`CardServer.cpp:884`): attribute
   300 ns at least; common memory the slowest non-function-specific
   device's, else 300 ns; a function-specific device (type 0xD, the Link
   Card's) sets the I/O speed, 165 ns at least.  The host discards them.
5. **A package on the card.** `LoadCardPackage` (`:933`) reads a
   CISTPL 0x8E package linearly - attribute memory's odd window bytes one
   after another through `TCardPipe::ReadChunk` (`CardPipe.cpp:67`), or
   common memory as it lies.  It is read before the handlers are asked, so
   a card can carry its own driver.
6. **Handlers.** Each handler's `RecognizeCard` in turn (`:1168`); the one
   that takes it gets `InstallServices(socket, card, 0)` and must answer
   `CardStatus()` with bit 0 set (`:654`).  **The card server never writes
   COR** (`SelectCardConfiguration` is `return 0`, `:779`): the handler
   does (`ATASimple.cpp:538`; the Link Card's, `LinkCard.cpp`).
7. **Bus widths.** Attribute memory and registers: byte accesses.  The
   ROM's ATA driver moves data with a 32-bit `ldr`/`str` on the data
   register and keeps sixteen bits (`ATASimple.cpp:448-468`).  The Link
   Card has eight data lines, so its driver makes byte accesses only, at
   even card addresses.  Run: 337 bytes fetched, in two chunks.
8. **Power when idle.** `VccOn`/`VccOff` count (`CardPower.cpp:120,156`);
   ten seconds after the last `VccOff` (`kVccDefaultTimeout`, `:56`; the
   idle countdown, `VccIdleOff`, `:459`) the socket's supply goes off.  A
   card that is a computer loses its state, so its handler holds `VccOn`
   from `InstallServices` to `RemoveServices`.  When the machine sleeps
   every handler gets `SuspendServices` and the supply goes off whoever
   holds it; on waking, `ResumeServices` (`CardServer.cpp:1561,1583`): the
   card starts cold and must be configured again.  Read, not run: the
   host's socket cannot show a card losing power.
9. **Interrupts.** A handler registers a proc for `kSocketCardIREQInt` and
   enables it (`CardSocket.h:81,180`).  Run: an interrupt taken
   for every chunk of every answer.  On the host the proc is called because the model
   called `HostCardSocketIREQ`, not because a pin fell.
10. **What the user sees.** A card with no store is told to the ROM's
    NewtonScript as `WeirdCardInserted(socket, ['link])`
    (`NewtCardEvents.cpp:157`).  For a type that is neither storage nor
    `'comm` the ROM's script reads `GetRoot().(cardType)` - a variable it
    does not have (`romsrc/objects/system/cardEventhandlers.ns:156`) - and
    throws.  Run: the exception is printed, no alert appears, the card
    works.  With no device at all the 'card' event would carry whatever its
    message last held (`CardServer.cpp:484`), which is why the handler names
    one device.

## On a real eMate

The host's C++ cannot be loaded there.  The equivalent is a package with a
protocol part implementing `TCardHandler` (ARM code, built with the DDK in
`headers/PCMCIA` and Newton C++ Tools) which the 'cdhl part handler adds to
the card server (`CardPartHandler.cpp:66`), plus something for scripts: a
comms tool, or NewtonScript-callable native functions in the package.
`LinkCard.cpp` is written to be that handler's source: it uses only
`TCardSocket`, `TCardPCMCIA`, `VccOn`/`VccOff` and byte accesses.
What it leans on that a Newton lacks is the global table the natives find
the handler in.

The host can already run such a part: a package's ARM `TCardHandler` is
loaded on `src/armcpu` and its card windows mapped so that its loads and
stores go through `CardBus*` (`ARMCardHandler.cpp:194`,
`PackageNativeCPU.cpp:376-418`, `docs/armcpu/README.md` "Protocol parts").
Kallisys's ATA Support's `TATACardHandler` runs this way against the ATA
model in ctest `host.NewtonATASupport.card`, whose pass expression names the
ARM handler's slots being called and the model's `command ec`
(`src/host/CMakeLists.txt`; not run for this work: it needs the fixtures and
was not looked at beyond its definition).  An
ARM build of the driver against this model is the natural next proof; it
needs an ARM toolchain that makes Newton packages, which this repository
does not have.

## Open

- **No driver installed** (the first thing a real eMate will do).  Run
  once by hand with `LinkCardInstall` taken out: every handler declines
  the card (the NIE's Lantern handler prints its id string, "Link Card" -
  it takes a card whose id string an Ethernet driver registered with the
  name server, `thirdparty/nie/LanternCardHandler.cpp:205`, a road not
  looked into here), recognition ends in `kError_Unrecognized_Card`
  (`CardServer.cpp:1251`) and the driver's calls answer nil.  What the
  user is shown was not looked at, and there is no ctest of it.  Nor was
  the sleep path run: `ResumeServices` writes COR and the interrupt enable again but
  does not wait for the card to boot.
- **Common memory or I/O?** The proof uses common memory because the host
  has no I/O space.  It is also what needs least of the Newton (no
  interface switch).  Whether the Voyager delivers IREQ from a card left in
  the memory interface is not known from this work.
- **Which byte lane a byte access uses** on the real bus is not measured.
  The card answers at even addresses only so that it need not be known: a
  word cycle and a CE1#-only byte cycle both put the even byte on D0-D7.
- **The CIS still says 1 KB of common memory** (CFTABLE_ENTRY, and
  `GetDeviceInfo`'s size) though only 0x00-0x1F answers.
- **Not in the ctest** (the driver never does these): the held reset, the
  registers before configuration, odd addresses.  Run once by hand, with
  reads and writes of the model put in `HostCardInsert` and taken out
  again: unconfigured, ID read 4E 4C 43 01, IRQ (after a write of 0x80),
  DATA and STATUS 0, addresses 0x09 and 0x20 FF; COR 0xC1 written read
  0xC0 with STATUS 0, then 0x41 read 0x40 and IRQ still ignored a write,
  then 0x41 again read 0x41 and IRQ took it; BEGIN after an answer left
  STATUS 0, LENGTH 0 and IRQ pending.  A command while BUSY being ignored
  was read, not run.
- **The card's own driver package (tuple 0x8E)** is not modelled.  The ROM
  reads it as linear memory; a card that decodes A0-A9 would have to count
  the address wrapping (the reads are sequential after a 7-byte look at
  the start, `CardServer.cpp:955-957`) or carry A10 and up.
- **The model's firmware runs only when STATUS is read** (a `shortcut:` in
  `HostLinkCard.cpp`), and the fetch is plain HTTP/1.0 to an address the
  host resolves; https, timeouts and requests over 1 KB are not there.
- `WeirdCardInserted`'s exception (10 above) wants a decision: live with it,
  name the device `'comm` (the ROM then tries AutoDock), or have the driver
  package define what the script looks for.
- `src/host/esp32/main/newton_sources.cmake` is generated
  (`tools/tdeck/idf_sources.py`, from a 32-bit build's compile commands)
  and does not list `hal/host/HostLinkCard.cpp` and `pcmcia/LinkCard.cpp`:
  **the ESP32 (T-Deck) build will not link until it is regenerated**
  (`HostCard.cpp`, `HostATA.cpp`, `HostCardSocket.cpp` and `HostStores.cpp`
  now call into them).
