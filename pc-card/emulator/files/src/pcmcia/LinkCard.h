/*
	File:		pcmcia/LinkCard.h

	Contains:	The Newton side of the Newton Link Card (the register
				contract: hal/host/HostLinkCard.h; docs/pcmcia/link-card.md):
				TLinkCardHandler, the card handler that takes the card - by
				its CISTPL_MANFID - writes its configuration option register
				and keeps its supply on, and the driver's three calls, which
				talk to the card's registers through hal/CardBus.h's byte
				accesses and nothing else.

	Written by:	the reconstruction (DEVIATION: no ROM counterpart.  On a
				Newton this is a driver package's card handler part - ARM
				code - which the card server takes through its 'cdhl part
				handler, CardPartHandler.h; the host registers this one
				itself, LinkCardInstall)
*/

#ifndef __LINKCARD_H
#define __LINKCARD_H

#ifndef __CARDHANDLER_H
#include "CardHandler.h"
#endif

PROTOCOL TLinkCardHandler : public TCardHandler
{
public:
	PROTOCOL_IMPL_HEADER_MACRO(TLinkCardHandler);

	TLinkCardHandler*	New(void);
	void			Delete(void);

	NewtonErr		RecognizeCard(TCardSocket* socket, TCardPCMCIA* card);
	NewtonErr		ParseUnrecognizedCard(TCardSocket* socket, TCardPCMCIA* card);
	NewtonErr		InstallServices(TCardSocket* socket, TCardPCMCIA* card, ULong configNumber);
	NewtonErr		RemoveServices(void);
	NewtonErr		SuspendServices(void);
	NewtonErr		ResumeServices(TCardSocket* socket, TCardPCMCIA* card, ULong configNumber);
	NewtonErr		EmergencyShutdown(void);
	NewtonErr		FormatCIS(TCardSocket* socket, TCardPCMCIA* card);
	char*			CardIdString(TCardPCMCIA* card);
	ULong			CardStatus(void);
	ULong			GetNumberOfDevice(void);
	void			GetDeviceInfo(ULong deviceNumber, ULong* cardType, TObjectId* cardPhys, void** cardDriverInfo, ULong* deviceOffset, ULong* deviceSize);
	void			SetCardServerPort(TObjectId port);
	void			SetRemovableHandler(Boolean removable);
	Boolean			GetRemovableHandler(void);
	long			CardSpecific(ULong selector, void* ptr, ULong something);

	TCardSocket*	fSocket;
	UByte*			fConfig;		// the configuration registers (attribute memory)
	UByte*			fRegisters;		// the register window (common memory)
	ULong			fInterrupts;	// IREQ interrupts taken
	UByte			fConfigIndex;	// what the configuration option register is given (LevIREQ and the index)
	Boolean			fRemovable;
};

// The handler registered and added to every socket (after InitCardServices).
void		LinkCardInstall(void);

// A request sent to the card in a socket: the bytes through the data port
// (a byte at a time: the card has no other), their length, the command.
// ==> kError_Bad_Parameters with no Link Card there, or more than 1 KB.
NewtonErr	LinkCardSend(ULong socket, UByte command, const UByte* request, ULong size);
// STATUS, RESULT and the interrupts taken so far.  ==> false with no card.
Boolean		LinkCardStatus(ULong socket, ULong* status, ULong* result, ULong* interrupts);
// The current chunk of the answer read (at most `size` bytes of it) and,
// if the card has MORE, the next one asked for (wait for READY again).
// ==> the number of bytes.
ULong		LinkCardReceive(ULong socket, UByte* buffer, ULong size);

#endif	/* __LINKCARD_H */
