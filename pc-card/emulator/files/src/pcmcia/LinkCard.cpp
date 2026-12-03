/*
	File:		pcmcia/LinkCard.cpp

	Contains:	The Newton Link Card's handler and driver (LinkCard.h).

	Written by:	the reconstruction (DEVIATION: no ROM counterpart)
*/

#include "LinkCard.h"
#include "HostLinkCard.h"		// the register contract
#include "CardBus.h"
#include "CardSocket.h"
#include "CardPCMCIA.h"
#include "CardPower.h"
#include "CardServer.h"
#include "OSErrors.h"

#include <string.h>

// shortcut: the driver finds the active handler here, in whatever task it
// is called from (the host's tasks share their memory); on a Newton the
// handler's device would be reached through GetDeviceInfo's driver pointer
// or a port.
static TLinkCardHandler*	gLinkCards[kMaxCardSockets];

// (a register's card address - even: the card has D0-D7 only, and every
// access is a byte's)
static inline volatile UByte*	Register(TLinkCardHandler* h, ULong r)	{ return h->fRegisters + (r ^ 3); }


PROTOCOL_IMPL_SOURCE_MACRO(TLinkCardHandler)
PROTOCOL_CLASSINFO(TLinkCardHandler, "TCardHandler", "", 0, 0, nil)


TLinkCardHandler*
TLinkCardHandler::New(void)
{
	fSocket = nil;
	fRemovable = false;
	return this;
}


void
TLinkCardHandler::Delete(void)
{
	RemoveServices();
}


// The card's IREQ: counted and acknowledged (interrupt level).
static NewtonErr
LinkCardInterrupt(void* object, TCardSocket* /*socket*/)
{
	TLinkCardHandler* h = (TLinkCardHandler*) object;
	h->fInterrupts++;
	CardBusWriteByte(Register(h, kLinkCardIRQ), kLinkIRQEnable | kLinkIRQPending);
	return noErr;
}


NewtonErr
TLinkCardHandler::RecognizeCard(TCardSocket* /*socket*/, TCardPCMCIA* card)
{
	return card->fManufactureId == kLinkCardManufacturer && card->fManufactureIdInfo == kLinkCardProduct
		&& card->fNumOfConfigEntry != 0 ? noErr : kError_Unrecognized_Card;
}


// The card's supply held on (the card server lets an idle socket's go, and
// the card is a computer that would start again), its configuration chosen,
// its ID checked, its interrupt taken.
NewtonErr
TLinkCardHandler::InstallServices(TCardSocket* socket, TCardPCMCIA* card, ULong configNumber)
{
	TCardConfiguration* config = card->GetCardConfiguration(configNumber);
	if (config == nil)
		return kError_Unrecognized_Card;
	VccOn((int) socket->SocketNumber(), false);
	fSocket = socket;
	fInterrupts = 0;
	fConfig = (UByte*) socket->AttributeMemBaseAddr() + card->fRegisterBaseAddress;
	fRegisters = (UByte*) socket->CommonMemBaseAddr() + config->fMemAddresses[0];
	fConfigIndex = (UByte) (kLinkCORLevelIREQ | config->fConfigurationNumber);		// 0x41
	CardBusWriteByte(fConfig + 3, fConfigIndex);
	static const char kID[] = "NLC\1";
	for (ULong i = 0; i < 4; i++)
		if (CardBusReadByte(Register(this, kLinkCardID + 2 * i)) != (UByte) kID[i])
		{
			RemoveServices();
			return kError_Unrecognized_Card;
		}
	socket->RegisterSocketInterrupt(kSocketCardIREQInt, LinkCardInterrupt, this);
	socket->EnableSocketInterrupt(kSocketCardIREQInt);
	CardBusWriteByte(Register(this, kLinkCardIRQ), kLinkIRQEnable | kLinkIRQPending);
	gLinkCards[socket->SocketNumber()] = this;
	return noErr;
}


NewtonErr
TLinkCardHandler::RemoveServices(void)
{
	if (fSocket != nil)
	{
		gLinkCards[fSocket->SocketNumber()] = nil;
		fSocket->DeregisterSocketInterrupt(kSocketCardIREQInt);
		VccOff((int) fSocket->SocketNumber());
		fSocket = nil;
	}
	return noErr;
}


// After a sleep the card has had no power (TCardServer::DoSysEventPowerOff):
// it is configured again.
// shortcut: no wait for the card to be READY first, which a card that
// boots a microcontroller will need - add it with the real card's timing.
NewtonErr
TLinkCardHandler::ResumeServices(TCardSocket*, TCardPCMCIA*, ULong)
{
	if (fSocket != nil)
	{
		CardBusWriteByte(fConfig + 3, fConfigIndex);
		CardBusWriteByte(Register(this, kLinkCardIRQ), kLinkIRQEnable | kLinkIRQPending);
	}
	return noErr;
}


NewtonErr	TLinkCardHandler::ParseUnrecognizedCard(TCardSocket*, TCardPCMCIA*)	{ return kError_Unrecognized_Card; }
NewtonErr	TLinkCardHandler::SuspendServices(void)								{ return noErr; }
NewtonErr	TLinkCardHandler::EmergencyShutdown(void)							{ return noErr; }
NewtonErr	TLinkCardHandler::FormatCIS(TCardSocket*, TCardPCMCIA*)				{ return kError_Call_Not_Implemented; }
char*		TLinkCardHandler::CardIdString(TCardPCMCIA* card)					{ return card->fProductName != nil ? card->fProductName : (char*) ""; }
ULong		TLinkCardHandler::CardStatus(void)									{ return 3; }		// there, both batteries good
ULong		TLinkCardHandler::GetNumberOfDevice(void)							{ return 1; }
void		TLinkCardHandler::SetCardServerPort(TObjectId)						{ }
void		TLinkCardHandler::SetRemovableHandler(Boolean removable)			{ fRemovable = removable; }
Boolean		TLinkCardHandler::GetRemovableHandler(void)							{ return fRemovable; }
long		TLinkCardHandler::CardSpecific(ULong, void*, ULong)					{ return kError_Call_Not_Implemented; }


// One device, of a type no store is made for: the application hears of a
// 'link' card (and the card server's 'card' event carries no other card's
// device - it sends what its message last held when a handler has none).
void
TLinkCardHandler::GetDeviceInfo(ULong /*deviceNumber*/, ULong* cardType, TObjectId* cardPhys, void** cardDriverInfo, ULong* deviceOffset, ULong* deviceSize)
{
	*cardType = 'link';
	*cardPhys = 0;
	*cardDriverInfo = nil;
	*deviceOffset = 0;
	*deviceSize = kLinkCardWindow;
}


void
LinkCardInstall(void)
{
	TLinkCardHandler::ClassInfo()->Register();
	for (ULong socket = 0; socket < gNumberOfHWSockets; socket++)
		gCardServer->AddCardHandler(socket, TLinkCardHandler::ClassInfo());
}


NewtonErr
LinkCardSend(ULong socket, UByte command, const UByte* request, ULong size)
{
	TLinkCardHandler* h = socket < kMaxCardSockets ? gLinkCards[socket] : nil;
	if (h == nil || size > kLinkCardRequestMax)
		return kError_Bad_Parameters;
	CardBusWriteByte(Register(h, kLinkCardCommand), kLinkCommandBegin);
	for (ULong i = 0; i < size; i++)
		CardBusWriteByte(Register(h, kLinkCardData), request[i]);
	CardBusWriteByte(Register(h, kLinkCardLength), (UByte) size);
	CardBusWriteByte(Register(h, kLinkCardLength + 2), (UByte) (size >> 8));
	CardBusWriteByte(Register(h, kLinkCardCommand), command);
	return noErr;
}


Boolean
LinkCardStatus(ULong socket, ULong* status, ULong* result, ULong* interrupts)
{
	TLinkCardHandler* h = socket < kMaxCardSockets ? gLinkCards[socket] : nil;
	if (h == nil)
		return false;
	*status = CardBusReadByte(Register(h, kLinkCardStatus));
	*result = CardBusReadByte(Register(h, kLinkCardResult)) | ((ULong) CardBusReadByte(Register(h, kLinkCardResult + 2)) << 8);
	*interrupts = h->fInterrupts;
	return true;
}


ULong
LinkCardReceive(ULong socket, UByte* buffer, ULong size)
{
	TLinkCardHandler* h = socket < kMaxCardSockets ? gLinkCards[socket] : nil;
	if (h == nil || (CardBusReadByte(Register(h, kLinkCardStatus)) & kLinkStatusReady) == 0)
		return 0;
	ULong length = CardBusReadByte(Register(h, kLinkCardLength)) | ((ULong) CardBusReadByte(Register(h, kLinkCardLength + 2)) << 8);
	if (length > size)
		length = size;
	for (ULong i = 0; i < length; i++)
		buffer[i] = CardBusReadByte(Register(h, kLinkCardData));
	if (CardBusReadByte(Register(h, kLinkCardStatus)) & kLinkStatusMore)
		CardBusWriteByte(Register(h, kLinkCardCommand), kLinkCommandNext);
	return length;
}
