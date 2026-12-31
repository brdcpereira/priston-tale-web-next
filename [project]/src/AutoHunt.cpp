// AutoHunt.cpp - "Auto Caça (Beta)" (web client): while it is on, the player attacks the nearest
// monster with the normal attack, one after the other, and drinks a potion when HP, stamina or
// mana falls below the percentage the player chose.
//
// It only does what a click on a monster and the potion keys do, so the server sees nothing new.
// The window is in sinMain.cpp (sinHuntDraw); PlayPat3D calls AutoHunt_Main() before the player's
// own Main(). The percentages are kept in the browser (localStorage, ptHunt).
#ifdef PT_WEB

#include <emscripten.h>

#include "smlib3d\\smd3d.h"
#include "smwsock.h"
#include "character.h"
#include "playmain.h"
#include "netplay.h"
#include "field.h"
#include "sinbaram\\sinlinkheader.h"
#include "AutoWalk.h"
#include "AutoHunt.h"

#define HEIGHT_MAX		(160*fONE)	// a monster this much higher or lower is on another floor
#define CHASE_TICKS		140			// two seconds without getting nearer: out of reach,
#define SKIP_MS			10000		// left alone for this long
#define POT_TICKS		70			// between two potions

extern int		MouseButton[3] , sinUsePotionDelayFlag;

static int		On = 0 , PotWait = 0 , Near , Still;
static int		Pot[HUNT_POTS] = { 50 , 30 , 30 } , PotRead = 0;
static DWORD	Owner;						// the character it was turned on for
static smCHAR	*Prey = 0;
static DWORD	SkipUntil[OTHER_PLAYER_MAX];

int AutoHunt_Active() { return On; }

int AutoHunt_Pot( int kind )
{
	if ( !PotRead ) {
		PotRead = 1;
		for( int cnt=0;cnt<HUNT_POTS;cnt++ )
			Pot[cnt] = EM_ASM_INT({
				try { var v = parseInt( ( localStorage.getItem('ptHunt') || '' ).split(',')[$0] ); } catch( e ) {}
				return v>=0 && v<=90 ? v : $1;
			} , cnt , Pot[cnt] );
	}
	return Pot[kind];
}

void AutoHunt_PotStep( int kind , int step )
{
	int to = AutoHunt_Pot( kind )+step*10;

	if ( to<0 || to>90 ) return;
	Pot[kind] = to;
	EM_ASM({ try { localStorage.setItem( 'ptHunt' , $0+','+$1+','+$2 ); } catch( e ) {} } , Pot[0] , Pot[1] , Pot[2] );
}

// stop going after the monster; a walk the player started by hand goes on
static void Leave()
{
	if ( Prey && lpCharMsTrace==Prey ) CancelAttack();
	if ( Prey && !MsTraceMode && !MouseButton[0] ) lpCurPlayer->MoveFlag = FALSE;
	Prey = 0;
}

void AutoHunt_Set( int on )
{
	if ( !lpCurPlayer || on==On ) return;
	On = on;
	if ( On ) {
		AutoWalk_Cancel();
		Owner = lpCurPlayer->dwObjectSerial;
		Prey = 0;
		PotWait = 0;
		ZeroMemory( SkipUntil , sizeof(SkipUntil) );
	}
	else {
		Leave();
		AttAutoCont = FALSE;
	}
}

// The first potion of a kind: from the three key slots, or else from the bag
static sITEM *FindPotion( DWORD code )
{
	sITEM	*bag = 0;

	for( int cnt=0;cnt<INVENTORY_MAXITEM;cnt++ ) {
		sITEM *item = &cInvenTory.InvenItem[cnt];
		if ( !item->Flag || item->Class!=ITEM_CLASS_POTION || ( item->CODE&sinITEM_MASK2 )!=code || item->sItemInfo.PotionCount<=0 ) continue;
		if ( item->ItemPosition>=11 && item->ItemPosition<=13 ) return item;
		if ( !bag ) bag = item;
	}
	return bag;
}

static void Drink()
{
	static const DWORD CODE[HUNT_POTS] = { sinPL1 , sinPS1 , sinPM1 };
	int		have[HUNT_POTS] = { sinGetLife() , sinGetStamina() , sinGetMana() };
	int		full[HUNT_POTS] = { sinChar->Life[1] , sinChar->Stamina[1] , sinChar->Mana[1] };
	sITEM	*item;

	if ( PotWait>0 ) { PotWait--; return; }
	if ( MouseItem.Flag || cTrade.OpenFlag ) return;		// items are being moved
	for( int kind=0;kind<HUNT_POTS;kind++ ) {
		if ( have[kind]*100>=full[kind]*AutoHunt_Pot( kind ) || !( item = FindPotion( CODE[kind] ) ) ) continue;
		if ( sinActionPotion() ) {
			pUsePotion = item;
			sinUsePotionDelayFlag = 1;
			PotWait = POT_TICKS;
		}
		return;
	}
}

static int Alive( smCHAR *lpChar )
{
	return lpChar->Flag && lpChar->Pattern && lpChar->MotionInfo && lpChar->MotionInfo->State!=CHRMOTION_STATE_DEAD &&
		lpChar->smCharInfo.State==smCHAR_STATE_ENEMY && lpChar->smCharInfo.Brood!=smCHAR_MONSTER_USER &&
		lpChar->smCharInfo.Life[0]>0 && lpChar->dwLastTransTime+DISPLAY_TRANS_TIME_OVER>=dwPlayTime;
}

static int Distance( smCHAR *lpChar )
{
	double x = ( lpChar->pX-lpCurPlayer->pX )/(double)fONE , z = ( lpChar->pZ-lpCurPlayer->pZ )/(double)fONE;
	return (int)sqrt( x*x+z*z );
}

static void Seek()
{
	int		cnt , dist , best = 0;

	Prey = 0;
	for( cnt=0;cnt<OTHER_PLAYER_MAX;cnt++ ) {
		smCHAR *lpChar = &chrOtherPlayer[cnt];
		if ( !Alive( lpChar ) || SkipUntil[cnt]>dwPlayTime || abs( lpChar->pY-lpCurPlayer->pY )>HEIGHT_MAX ) continue;
		dist = Distance( lpChar );
		if ( Prey && dist>=best ) continue;
		Prey = lpChar;
		best = dist;
	}
	if ( !Prey ) return;
	// what a Shift+click on it does, with the normal attack
	CancelAttack();
	lpCharMsTrace = Prey;
	MsTraceMode = TRUE;
	MsTraceCount = 0;
	AttAutoCont = TRUE;
	Near = best;
	Still = 0;
}

void AutoHunt_Main()
{
	int		state;

	if ( !On || !lpCurPlayer || !lpCurPlayer->MotionInfo ) return;
	state = lpCurPlayer->MotionInfo->State;
	if ( lpCurPlayer->dwObjectSerial!=Owner || state==CHRMOTION_STATE_DEAD || sinGetLife()<=0 ) { AutoHunt_Set( 0 ); return; }
	if ( lpCurPlayer->PlayStunCount || lpCurPlayer->OnStageField<0 ) return;
	if ( AutoWalk_Active() ) { Prey = 0; return; }			// "Ir até aqui" goes first
	Drink();
	if ( cTrade.OpenFlag || StageField[ lpCurPlayer->OnStageField ]->State==FIELD_STATE_VILLAGE ) { Leave(); return; }

	if ( Prey && MsTraceMode && lpCharMsTrace==Prey ) {
		if ( state==CHRMOTION_STATE_ATTACK || state==CHRMOTION_STATE_SKILL || state==CHRMOTION_STATE_EAT ) { Still = 0; Near = Distance( Prey ); return; }
		int dist = Distance( Prey );
		if ( dist<Near-12 ) { Near = dist; Still = 0; }
		else if ( ++Still>CHASE_TICKS ) {
			SkipUntil[Prey-chrOtherPlayer] = dwPlayTime+SKIP_MS;
			Leave();
		}
		return;
	}
	if ( Prey ) Leave();										// dead, or the player clicked something else
	if ( MsTraceMode || MouseButton[0] || MouseButton[1] || lpCurPlayer->MoveFlag ) return;		// by hand
	if ( state==CHRMOTION_STATE_STAND || state==CHRMOTION_STATE_WALK || state==CHRMOTION_STATE_RUN ) Seek();
}

#endif
