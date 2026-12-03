/*
	File:		hal/host/HostLinkCard.cpp

	Contains:	The host's model of the Newton Link Card (HostLinkCard.h,
				which has the register contract): the registers, and behind
				them a stand-in for the card's firmware - ECHO, and an HTTP
				GET made with the host's sockets (plain http, HTTP/1.0, the
				answer read until the server closes).

				The firmware takes a step each time STATUS is read while it
				is BUSY (HostSockets.h never waits), so a driver sees a card
				that is busy for a while, as the real one will be.
				shortcut: nothing runs between STATUS reads, so a driver that
				only sleeps on the interrupt would wait for ever; give the
				model a host interrupt source (HostInterruptSources.h) when
				one does.

	Written by:	the reconstruction (DEVIATION: a card is hardware)
*/

#include "HostLinkCard.h"
#include "HostCard.h"
#include "HostSockets.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

namespace
{
	const ULong	kMaxAnswer = 1 << 20;

	// The CIS: this array is what the card's firmware serves, a byte at
	// each even address of attribute memory.
	const UByte	kCIS[] =
	{
		0x01, 3, 0xD9, 0x08, 0xFF,							// CISTPL_DEVICE: function specific, 250 ns, 1 KB
		0x15, 23, 4, 1, 'n','e','w','t','o','n','-','h','w',0, 'L','i','n','k',' ','C','a','r','d',0, 0xFF,	// CISTPL_VERS_1
		0x20, 4, kLinkCardManufacturer & 0xFF, kLinkCardManufacturer >> 8, kLinkCardProduct & 0xFF, kLinkCardProduct >> 8,	// CISTPL_MANFID
		0x21, 2, 0x06, 0x00,								// CISTPL_FUNCID: a network adapter
		0x1A, 5, 0x01, 0x01, kLinkCardCOR & 0xFF, kLinkCardCOR >> 8, 0x03,	// CISTPL_CONFIG: last index 1, COR and CSR
		0x1B, 7, 0xC1, 0x00, 0x21, 0x01, 0x55, 0x04, 0x00,	// CISTPL_CFTABLE_ENTRY: index 1, default, memory, Vcc 5 V, 1 KB at 0
		0x14, 0,											// CISTPL_NO_LINK
		0xFF												// CISTPL_END
	};

	enum { kIdle, kConnecting, kSending, kReceiving };

	struct HostLinkCard
	{
		UByte	fCOR;
		UByte	fStatus;
		UByte	fIRQ;				// kLinkIRQPending | kLinkIRQEnable
		ULong	fResult;
		ULong	fRequestLength;		// LENGTH as written
		UByte	fRequest[kLinkCardRequestMax + 1];
		ULong	fRequestCount;		// bytes written to DATA
		UByte*	fAnswer;			// the whole answer (an HTTP answer with its headers)
		ULong	fAnswerSize;
		ULong	fNext;				// the next byte DATA gives
		ULong	fChunkEnd;			// where the current chunk ends
		int		fState;
		int		fSocket;
		char	fHTTP[kLinkCardRequestMax + 64];	// the request line and headers
		ULong	fSent;
	};
	HostLinkCard	gLinkCards[kHostCardSockets];

	void
	Reset(HostLinkCard* c)
	{
		if (c->fState != kIdle)
			HostSocketClose(c->fSocket);
		free(c->fAnswer);
		memset(c, 0, sizeof(HostLinkCard));
	}

	// The answer (from `start` on) offered a chunk at a time
	void
	Finish(ULong socket, HostLinkCard* c, ULong start, ULong result)
	{
		c->fState = kIdle;
		c->fResult = result;
		c->fNext = start;
		c->fChunkEnd = start + kHostLinkCardChunk < c->fAnswerSize ? start + kHostLinkCardChunk : c->fAnswerSize;
		c->fStatus = (UByte) (kLinkStatusReady | (c->fChunkEnd < c->fAnswerSize ? kLinkStatusMore : 0));
		c->fIRQ |= kLinkIRQPending;
		if (c->fIRQ & kLinkIRQEnable)
			HostCardSocketIREQ(socket);
	}

	void
	Fail(ULong socket, HostLinkCard* c, ULong error)
	{
		if (c->fState != kIdle)
			HostSocketClose(c->fSocket);
		c->fAnswerSize = 0;
		Finish(socket, c, 0, error);
		c->fStatus = kLinkStatusError;
	}

	// HTTP GET begun: http://host[:port][/path]
	void
	StartGet(ULong socket, HostLinkCard* c)
	{
		char host[kLinkCardRequestMax + 1];
		unsigned port = 80;
		const char* url = (const char*) c->fRequest;
		c->fRequest[c->fRequestLength] = 0;
		if (strncmp(url, "http://", 7) != 0)
			return Fail(socket, c, 1);
		url += 7;
		size_t n = strcspn(url, ":/");
		memcpy(host, url, n);
		host[n] = 0;
		url += n;
		if (*url == ':')
		{
			port = (unsigned) strtoul(url + 1, nil, 10);
			url += strcspn(url, "/");
		}
		uint32_t address;
		int count = 0;
		HostSocketsInit();
		if (n == 0 || port == 0 || port > 0xFFFF)
			return Fail(socket, c, 1);
		if (HostResolveName(host, &address, 1, &count) != kHostSocketOK || count < 1
		 || HostTCPConnect(address, (uint16_t) port, &c->fSocket) < 0)
			return Fail(socket, c, 2);
		snprintf(c->fHTTP, sizeof(c->fHTTP), "GET %s HTTP/1.0\r\nHost: %s\r\nConnection: close\r\n\r\n", *url ? url : "/", host);
		c->fSent = 0;
		c->fState = kConnecting;
	}

	// The firmware's turn (STATUS read while BUSY)
	void
	Step(ULong socket, HostLinkCard* c)
	{
		size_t count = 0;
		int r;
		if (c->fState == kConnecting)
		{
			if ((r = HostSocketConnected(c->fSocket)) == kHostSocketWouldBlock)
				return;
			if (r != kHostSocketOK)
				return Fail(socket, c, 2);
			c->fState = kSending;
		}
		if (c->fState == kSending)
		{
			size_t length = strlen(c->fHTTP);
			if (HostSocketSend(c->fSocket, c->fHTTP + c->fSent, length - c->fSent, &count) < 0)
				return Fail(socket, c, 2);
			if ((c->fSent += (ULong) count) < length)
				return;
			c->fState = kReceiving;
		}
		while (c->fState == kReceiving)
		{
			UByte buffer[2048];
			r = HostSocketReceive(c->fSocket, buffer, sizeof(buffer), &count);
			if (r == kHostSocketWouldBlock)
				return;
			if (r == kHostSocketOK && count > 0)
			{
				UByte* grown = c->fAnswerSize + count <= kMaxAnswer ? (UByte*) realloc(c->fAnswer, c->fAnswerSize + count) : nil;
				if (grown == nil)
					return Fail(socket, c, 4);
				memcpy(grown + c->fAnswerSize, buffer, count);
				c->fAnswer = grown;
				c->fAnswerSize += (ULong) count;
				continue;
			}
			if (r != kHostSocketClosed)
				return Fail(socket, c, 2);
			// all of it: "HTTP/1.x NNN ...", the headers, a blank line, the body
			HostSocketClose(c->fSocket);
			c->fState = kIdle;
			ULong body = 0;
			while (body + 4 <= c->fAnswerSize && memcmp(c->fAnswer + body, "\r\n\r\n", 4) != 0)
				body++;
			if (c->fAnswerSize < 12 || memcmp(c->fAnswer, "HTTP/1.", 7) != 0 || body + 4 > c->fAnswerSize)
				return Fail(socket, c, 3);
			return Finish(socket, c, body + 4, (ULong) strtoul((const char*) c->fAnswer + 9, nil, 10));
		}
	}

	void
	Command(ULong socket, HostLinkCard* c, UByte command)
	{
		if (command == kLinkCommandBegin)
		{
			UByte cor = c->fCOR, irq = c->fIRQ;
			Reset(c);								// (both queues empty, STATUS 0)
			c->fCOR = cor;
			c->fIRQ = irq;
			return;
		}
		if (c->fStatus & kLinkStatusBusy)
			return;									// (busy: not listening)
		c->fStatus = kLinkStatusBusy;				// taken: exactly BUSY, till Finish or Fail
		if (command == kLinkCommandNext)
			return Finish(socket, c, c->fChunkEnd, c->fResult);
		free(c->fAnswer);							// the last answer's unread bytes go
		c->fAnswer = nil;
		c->fAnswerSize = c->fNext = c->fChunkEnd = 0;
		if (c->fRequestLength > c->fRequestCount)
			Fail(socket, c, 1);
		else if (command == kLinkCommandEcho)
		{
			if ((c->fAnswer = (UByte*) malloc(c->fRequestLength + 1)) == nil)
				return Fail(socket, c, 4);
			memcpy(c->fAnswer, c->fRequest, c->fRequestLength);
			c->fAnswerSize = c->fRequestLength;
			Finish(socket, c, 0, 0);
		}
		else if (command == kLinkCommandHTTPGet)
			StartGet(socket, c);
		else
			Fail(socket, c, 1);
	}

	UByte
	ReadData(HostLinkCard* c)
	{
		return c->fNext < c->fChunkEnd ? c->fAnswer[c->fNext++] : 0;
	}

	void
	WriteData(HostLinkCard* c, UByte value)
	{
		if (c->fRequestCount < kLinkCardRequestMax)
			c->fRequest[c->fRequestCount++] = value;
	}
}


const UByte*
HostLinkCardCIS(ULong* size)
{
	static_assert(sizeof(kCIS) <= kLinkCardCISMax, "the CIS and the configuration registers share 1 KB");
	*size = sizeof(kCIS);
	return kCIS;
}


void
HostLinkCardChanged(ULong socket)
{
	if (socket < kHostCardSockets)
		Reset(&gLinkCards[socket]);
}


Boolean
HostLinkCardInterrupt(ULong socket)
{
	return socket < kHostCardSockets && HostCardType(socket) == kHostCardTypeLink
		&& gLinkCards[socket].fIRQ == (kLinkIRQPending | kLinkIRQEnable);
}


UByte
HostLinkCardRead(ULong socket, Boolean attribute, ULong address)
{
	HostLinkCard* c = &gLinkCards[socket];
	if (attribute)
		return address == kLinkCardCOR ? c->fCOR	// (bit 7 while the reset is held)
			 : address == kLinkCardCSR ? (UByte) ((c->fIRQ & kLinkIRQPending) << 1)
			 : *((UByte*) HostCardAttributeMemory(socket) + (address ^ 3));		// the CIS
	if ((address & 1) || address >= kLinkCardRegisters)
		return 0xFF;								// eight data lines: nothing at an odd address
	if (address < kLinkCardID + 8)
		return (UByte) "NLC\1"[(address - kLinkCardID) / 2];
	if ((c->fCOR & kLinkCORIndex) != 1)
		return 0;									// not configured: only ID answers
	switch (address)
	{
	case kLinkCardStatus:
		if (c->fStatus & kLinkStatusBusy)
			Step(socket, c);
		return c->fStatus;
	case kLinkCardIRQ:			return c->fIRQ;
	case kLinkCardLength:		return (UByte) (c->fChunkEnd - c->fNext);
	case kLinkCardLength + 2:	return (UByte) ((c->fChunkEnd - c->fNext) >> 8);
	case kLinkCardData:			return ReadData(c);
	case kLinkCardResult:		return (UByte) c->fResult;
	case kLinkCardResult + 2:	return (UByte) (c->fResult >> 8);
	}
	return 0;
}


void
HostLinkCardWrite(ULong socket, Boolean attribute, ULong address, UByte value)
{
	HostLinkCard* c = &gLinkCards[socket];
	if (attribute)
	{
		if (address == kLinkCardCOR)
		{
			// SRESET is held: the card is reset for as long as it is set, and
			// the write that clears it configures nothing
			Boolean held = (c->fCOR & kLinkCORReset) != 0;
			if (value & kLinkCORReset)
				Reset(c);
			c->fCOR = (value & kLinkCORReset) || held ? (UByte) (value & (kLinkCORReset | kLinkCORLevelIREQ)) : value;
		}
		return;
	}
	if ((c->fCOR & kLinkCORIndex) != 1)
		return;										// (and nothing at an odd address, or past the registers: no case below)
	switch (address)
	{
	case kLinkCardCommand:		Command(socket, c, value); break;
	case kLinkCardIRQ:
		c->fIRQ = (UByte) ((c->fIRQ & kLinkIRQPending & ~value) | (value & kLinkIRQEnable));
		break;
	case kLinkCardLength:		c->fRequestLength = (c->fRequestLength & 0xFF00) | value; break;
	case kLinkCardLength + 2:	c->fRequestLength = (c->fRequestLength & 0x00FF) | ((ULong) value << 8); break;
	case kLinkCardData:			WriteData(c, value); break;
	}
}

