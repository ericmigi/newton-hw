/*
	File:		hal/host/HostLinkCard.h

	Contains:	The Newton Link Card - a PC card that is neither memory nor a
				disk: a microcontroller with a network behind a small
				register window (the newton-hw project's RP2354B card) - as
				the host models it (HostLinkCard.cpp), and THE REGISTER
				CONTRACT between a Newton driver and the card's firmware.
				docs/pcmcia/link-card.md says how each fact here was found.

				The card decodes A0-A9 only: 1 KB of attribute memory and
				1 KB of common memory, each repeating every 1 KB.  All
				addresses below are CARD addresses (what the card sees on
				A0-A9); the MessagePad's bus puts card byte a at window
				offset a ^ 3 (hal/CardBus.h).

				The card has D0-D7 only (an FPGA bus slave), so everything
				it has is at an EVEN address, in common memory as in
				attribute memory: whether the host makes a word cycle (both
				CE1# and CE2#) or a byte cycle (CE1# alone), the even byte
				is the one on D0-D7.  Register r is at card address 2r.
				Every access is a byte access: there is no 16-bit data port.

	Attribute memory (even addresses only, as on every 8-bit attribute plane)
		0x000-0x3EE	the CIS, a byte at each even address: 504 bytes at most
					(kLinkCardCISMax); CISTPL_DEVICE first, as the ROM's
					ValidateCIS wants
		0x3F0		COR, the configuration option register (at 0x3F0 only).
					Bits 0-5 the configuration index: 1, the registers below
					answer; 0, as after a reset, only ID does.  Bit 6,
					LevIREQ, is kept and read back (the interrupt is a
					level whatever it says).  Bit 7, SRESET, is HELD: while
					it is set the card is reset (index 0, the interrupt
					cleared and disabled, both queues empty, STATUS 0) and
					COR reads 0x80 with bit 6; the write that clears it
					only lets the card go - the index in that write is not
					taken, so a driver writes COR once more.  A driver
					writes 0x41: level interrupts, index 1
		0x3F2		CSR, the configuration and status register (at 0x3F2
					only): bit 1 reads 1 while the interrupt is pending
		0x3F4-0x3FE	read 0: the registers have no aliases

	Common memory: registers at the even addresses 0x00-0x1E.  Every odd
	address, and everything from 0x20 up, reads 0xFF and ignores writes; an
	even address below 0x20 that is not named here reads 0.  (The Newton
	reads card bytes 0-3 before any driver runs - ValidateCIS looking for a
	mirrored CIS - so nothing there may have a side effect, nor read
	03 03 01 01: it reads 4E FF 4C FF.)
		0x00,0x02,0x04,0x06 (r0-r3) R
					 ID: 'N' 'L' 'C' and the contract's version (1).  It
					 answers before the card is configured, and reading it
					 does nothing else
		0x08 (r4) R	 STATUS: 0x80 BUSY (the card is working), 0x40 READY (a
					 chunk of the answer is in the data port), 0x02 MORE
					 (another chunk follows this one), 0x01 ERROR
		0x08 (r4) W	 COMMAND: 0x01 BEGIN (a new request), 0x02 NEXT (the
					 next chunk, after MORE), 0x10 ECHO (the answer is the
					 request), 0x20 HTTP GET (the request is a URL; the
					 answer is the body, RESULT the HTTP status)
		0x0A (r5) R	 IRQ: bit 0 pending (set when STATUS goes READY or ERROR)
		0x0A (r5) W	 IRQ: bit 0 acknowledges (clears pending), bit 7 enables
					 the READY/IREQ# pin, which is then low while pending
		0x0C,0x0E (r6,r7) RW
					 LENGTH, low byte first.  Read: the bytes of the current
					 chunk still in the data port.  Written after a request's
					 data and before its command: the request's length
		0x10 (r8) RW DATA, the data port: one byte for each access, the port
					 counting on by itself.  Read with nothing left: 0
		0x18,0x1A (r12,r13) R
					 RESULT, low byte first: the HTTP status, 0 for ECHO;
					 with ERROR, 1 bad request, 2 no connection, 3 bad
					 answer, 4 answer too long

	Until COR's index is 1 only ID answers: the other registers read 0,
	writes to them are ignored, and a read of DATA takes nothing.

	Commands.  BEGIN is done at once, whatever the card is doing: both
	queues (the request's bytes, the answer's) are emptied and STATUS is 0 -
	never BUSY.  (It leaves IRQ as it is.)  Any other command written while
	STATUS says BUSY is ignored.  A command that is taken makes STATUS
	exactly BUSY - READY, MORE and ERROR left from the last one are gone -
	and the answer bytes not yet read are thrown away.

	A request: COMMAND BEGIN; the request's bytes into DATA; LENGTH; the
	command.  The card answers BUSY until STATUS says READY (LENGTH and
	RESULT are then good, and the interrupt is pending) or ERROR.  The
	driver reads LENGTH bytes from DATA and, if MORE, writes NEXT and waits
	for READY again.  A chunk is 2048 bytes at most (kLinkCardChunkMax; the
	model's are kHostLinkCardChunk bytes); a request is 1024 at most
	(kLinkCardRequestMax).

	Written by:	the reconstruction (DEVIATION: a card is hardware)
*/

#ifndef __HAL_HOSTLINKCARD_H
#define __HAL_HOSTLINKCARD_H

#ifndef __NEWTON_H
#include "Newton.h"
#endif

enum
{
	kLinkCardCOR = 0x3F0, kLinkCardCSR = 0x3F2, kLinkCardCISMax = 0x3F0 / 2,
	kLinkCardManufacturer = 0x4E48,			// 'NH': a placeholder, not an id the PCMCIA assigned
	kLinkCardProduct = 0x4C43,				// 'LC'
	kLinkCardWindow = 0x400,				// what the card decodes of each memory
	kLinkCORIndex = 0x3F, kLinkCORLevelIREQ = 0x40, kLinkCORReset = 0x80,

	// common memory: card addresses, all even; a register's second byte (and
	// each further byte of ID) is 2 on
	kLinkCardID = 0x00, kLinkCardStatus = 0x08, kLinkCardCommand = 0x08, kLinkCardIRQ = 0x0A,
	kLinkCardLength = 0x0C, kLinkCardData = 0x10, kLinkCardResult = 0x18,
	kLinkCardRegisters = 0x20,				// nothing from here up
	kLinkCardRequestMax = 1024, kLinkCardChunkMax = 2048,

	kLinkStatusBusy = 0x80, kLinkStatusReady = 0x40, kLinkStatusMore = 0x02, kLinkStatusError = 0x01,
	kLinkCommandBegin = 0x01, kLinkCommandNext = 0x02, kLinkCommandEcho = 0x10, kLinkCommandHTTPGet = 0x20,
	kLinkIRQPending = 0x01, kLinkIRQEnable = 0x80
};

// HostCardInsert's path for the card: there is no image file, the model is
// the card (`newton --card link:`, HostInsertCard(0, "link:")).
#define kHostLinkCardPath	"link:"
const ULong	kHostLinkCardChunk = 256;

// The card's CIS, in its natural order (HostCard.cpp lays it out in the
// attribute window).
const UByte*	HostLinkCardCIS(ULong* size);
// The card put in or taken out: its firmware starts afresh.
void			HostLinkCardChanged(ULong socket);
// Whether the card holds READY/IREQ# low.
Boolean			HostLinkCardInterrupt(ULong socket);
// A register read or written: a card address in attribute or common memory.
UByte			HostLinkCardRead(ULong socket, Boolean attribute, ULong address);
void			HostLinkCardWrite(ULong socket, Boolean attribute, ULong address, UByte value);

#endif	/* __HAL_HOSTLINKCARD_H */
