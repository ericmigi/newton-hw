# Emulator side of the Link Card

The software proof of this card lives in the newton-re repository (the Newton OS reconstruction), not here:
a model of the card as the Newton sees it, a Newton-side driver, and a demo that fetches a web page through it.
This folder is a copy, taken 2026-12-02 from an uncommitted working tree of newton-re (base commit 0e2fc147).

| File | What |
|---|---|
| `link-card.patch` | Everything: `git diff` against 0e2fc147, 21 files (15 changed, 6 new). |
| `files/` | The six new files on their own, at their newton-re paths, for reading. |

To use it, apply the patch to a newton-re checkout and build that tree:

    cd <newton-re> && git apply <this folder>/link-card.patch
    cmake --build build/host && ctest --test-dir build/host -R NewtonLinkCard --output-on-failure

`files/src/hal/host/HostLinkCard.h` is the register contract; `../fpga/linkcard.v` implements the same list.
`files/docs/pcmcia/link-card.md` says what the emulator does and does not model.

Not done: the driver still expects an interrupt for every chunk. The real card, in memory mode, gives none
(pin 16 is plain READY), so the driver needs a polling path before it meets hardware.
