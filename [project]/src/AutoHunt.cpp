// AutoHunt.cpp - "Auto Caça (Beta)" (web client): while it is on, the player attacks the nearest
// monster, one after the other, with the skills chosen for it (each from a number of monsters
// close by) or else the normal attack, keeps the chosen buffs up, picks up the chosen kinds of
// items between two monsters, and drinks a potion when HP, stamina or mana falls below the
// percentage the player chose.
//
// It only does what clicks and the potion keys do, so the server sees nothing new.
// The window is in sinMain.cpp (sinHuntDraw); PlayPat3D calls AutoHunt_Main() before the player's
// own Main(), and AutoHunt_Skill() for the attack. The choices are kept in the browser
// (localStorage: ptHunt, ptHuntSkill by skill code, ptHuntDrop).
#ifdef PT_WEB

#include <emscripten.h>

#include "smlib3d\\smd3d.h"
#include "smwsock.h"
#include "character.h"
#include "playmain.h"
#include "netplay.h"
#include "field.h"
#include "sinbaram\\sinlinkheader.h"
#include "HoBaram\\HoLinkHeader.h"
#include "sinbaram\\NewClassSkill.h"
#include "SkillSub.h"
#include "AutoWalk.h"
#include "AutoHunt.h"

#define HEIGHT_MAX		(160*fONE)	// a monster this much higher or lower is on another floor
#define CHASE_TICKS		140			// two seconds without getting nearer: out of reach,
#define SKIP_MS			10000		// left alone for this long
#ifndef SIN_SKILL_USE_NOT
#define SIN_SKILL_USE_NOT	0x04000000	// a passive skill: as in sinSkill_Info.h, which also holds the tables
#endif
#define POT_TICKS		70			// between two potions
#define CROWD_RANGE		150			// monsters this close to the target count for a skill
#define AROUND_RANGE	110			// and to the player, for a skill cast around the player
#define BUFF_MS			15000		// a buff is not cast again sooner, whatever the game says of it
#define LOOT_RANGE		500
#define LOOT_TICKS		25			// after picking one up: the server answers
#define DROP_TICKS		40			// after a monster dies: its items appear
#define LOOT_SKIP		16			// items just tried, left alone for SKIP_MS
#define FOLLOW_FAR		650			// this far from the party's leader, goes to them
#define FOLLOW_NEAR		200			// until this near
#define FOLLOW_STRAY	300			// the leader walked on this much: a new way
#define FOLLOW_MS		1500		// but not sooner than this
#define FOLLOW_WAIT		8000		// no way, or the player took over: tries again after this
#define PREY_RANGE		450			// monsters this close to the leader are hunted
#define BAG_MS			60000		// with a full bag, only gold for this long

extern int		MouseButton[3] , sinUsePotionDelayFlag;

static int		On = 0 , PotWait = 0 , Near , Still;
static int		Pot[HUNT_POTS] = { 50 , 30 , 30 } , PotRead = 0;
static DWORD	Owner;						// the character it was turned on for
static smCHAR	*Prey = 0;
static DWORD	SkipUntil[OTHER_PLAYER_MAX];

static int		Use[SIN_MAX_USE_SKILL] , Chosen = 0;
static DWORD	UseCode[SIN_MAX_USE_SKILL];	// the skill each Use[] was read for
static DWORD	SkillWait[SIN_MAX_USE_SKILL];
static int		Drops = -1;					// one bit for each kind; -1: not read yet
static scITEM	*Loot = 0;
static int		Group = -1;					// one bit for each of HUNT_GROUP; -1: not read yet
static int		Following = 0 , FollowX , FollowZ , FollowTries = 0;
static DWORD	FollowNext = 0;
static int		LootWait = 0 , Refused = 0 , SkipAt = 0;
static DWORD	BagUntil = 0 , GoldUntil = 0;	// GoldUntil: a pile over the character's gold limit was left on the ground
static int		NoPotion = 0 , Alone = 0;	// told about the missing HP potions; no monster found
static struct { int x , z; DWORD until; } Tried[LOOT_SKIP];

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

// ---- skills
static int Listed( const DWORD *list , DWORD code )
{
	while( *list && *list!=code ) list++;
	return *list!=0;
}

int AutoHunt_SkillKind( int index )
{
	// what OpenPlaySkill (SkillSub.cpp) casts on the player; any other active skill needs a target
	static const DWORD around[] = { SKILL_PIKE_WIND , SKILL_GROUND_PIKE , SKILL_VENOM_SPEAR , SKILL_ROAR , SKILL_COMPULSION ,
		SKILL_DIVINE_LIGHTNING , SKILL_EXTINCTION , SKILL_DIASTROPHISM , SKILL_DISTORTION , 0 };
	static const DWORD buff[] = { SKILL_EXTREME_SHIELD , SKILL_PHYSICAL_ABSORB , SKILL_MAXIMIZE , SKILL_AUTOMATION , SKILL_METAL_ARMOR ,
		SKILL_SPARK_SHIELD , SKILL_MAGNETIC_SPHERE , SKILL_METAL_GOLEM , SKILL_CONCENTRATION , SKILL_SWIFT_AXE , SKILL_BERSERKER ,
		SKILL_VAGUE , SKILL_SCOUT_HAWK , SKILL_FALCON , SKILL_GOLDEN_FALCON , SKILL_RECALL_WOLVERIN , SKILL_FORCE_OF_NATURE ,
		SKILL_HOLY_BODY , SKILL_HOLY_VALOR , SKILL_DRASTIC_SPIRIT , SKILL_DIVINE_INHALATION , SKILL_GODLY_SHIELD , SKILL_GOD_BLESS ,
		SKILL_WINDY , SKILL_TRIUMPH_OF_VALHALLA , SKILL_HALL_OF_VALHALLA , SKILL_FROST_JAVELIN , SKILL_HOLY_REFLECTION ,
		SKILL_VIRTUAL_LIFE , SKILL_REGENERATION_FIELD , SKILL_SUMMON_MUSPELL , SKILL_ZENITH , SKILL_ENCHANT_WEAPON ,
		SKILL_ENERGY_SHIELD , SKILL_SPIRIT_ELEMENTAL , SKILL_DANCING_SWORD , SKILL_FIRE_ELEMENTAL , 0 };
	// healing and reviving, life for mana, hiding, and taming the monster
	static const DWORD never[] = { SKILL_HEALING , SKILL_GRAND_HEALING , SKILL_RESURRECTION , SKILL_AGONY , SKILL_VANISH , SKILL_HOLY_INCANTATION , 0 };
	sSKILL		*lpSkill;
	sNCSKILL	*nc;

	if ( index<1 || index>=SIN_TIER5_FIRST ) return HUNT_SKILL_NONE;		// ponytail: tier 5 is switched off on this server
	lpSkill = &sinSkill.UseSkill[index];
	if ( !lpSkill->Flag || lpSkill->Point<1 || lpSkill->Point>10 || lpSkill->Skill_Info.USECODE==SIN_SKILL_USE_NOT ) return HUNT_SKILL_NONE;
	if ( ( nc = NC_FindCode( lpSkill->CODE ) )!=0 ) {
		switch( nc->Kind ) {
		case NCK_PENDING: case NCK_PASSIVE: return HUNT_SKILL_NONE;
		case NCK_BUFF: case NCK_SUMMON: return HUNT_SKILL_BUFF;
		case NCK_AREA_SELF: case NCK_DEBUFF_SELF: case NCK_POISON_SELF: case NCK_MAGIC_AREA_SELF: return HUNT_SKILL_AROUND;
		}
		return HUNT_SKILL_TARGET;
	}
	if ( Listed( never , lpSkill->CODE ) ) return HUNT_SKILL_NONE;
	return Listed( buff , lpSkill->CODE ) ? HUNT_SKILL_BUFF : Listed( around , lpSkill->CODE ) ? HUNT_SKILL_AROUND : HUNT_SKILL_TARGET;
}

int AutoHunt_SkillUse( int index )
{
	DWORD code = sinSkill.UseSkill[index].CODE;

	if ( UseCode[index]!=code ) {
		UseCode[index] = code;
		Use[index] = EM_ASM_INT({
			try { return JSON.parse( localStorage.getItem('ptHuntSkill') || '{}' )[$0>>>0] | 0; } catch( e ) { return 0; }
		} , code );
		if ( Use[index]<0 || Use[index]>HUNT_CROWD_MAX ) Use[index] = 0;
	}
	return Use[index];
}

void AutoHunt_SkillStep( int index , int step )
{
	int to = AutoHunt_SkillUse( index )+step , kind = AutoHunt_SkillKind( index );

	if ( kind==HUNT_SKILL_NONE || to<0 || to>( kind==HUNT_SKILL_BUFF ? 1 : HUNT_CROWD_MAX ) ) return;
	Use[index] = to;
	EM_ASM({
		try {
			var s = JSON.parse( localStorage.getItem('ptHuntSkill') || '{}' );
			s[$0>>>0] = $1;
			localStorage.setItem( 'ptHuntSkill' , JSON.stringify( s ) );
		} catch( e ) {}
	} , UseCode[index] , to );
}

// ---- items on the ground
static void ReadDrops()
{
	if ( Drops<0 ) Drops = EM_ASM_INT({
		try { var v = parseInt( localStorage.getItem('ptHuntDrop') ); } catch( e ) {}
		return v>=0 ? v & $0 : $0;
	} , (1<<HUNT_DROPS)-1 );
}

int AutoHunt_Drop( int kind ) { ReadDrops(); return ( Drops>>kind )&1; }

void AutoHunt_DropFlip( int kind )
{
	ReadDrops();
	Drops ^= 1<<kind;
	EM_ASM({ try { localStorage.setItem( 'ptHuntDrop' , $0 ); } catch( e ) {} } , Drops );
}

// ---- with a party
int AutoHunt_Group( int kind )
{
	if ( Group<0 ) Group = EM_ASM_INT({
		try { var v = parseInt( localStorage.getItem('ptHuntGroup') ); } catch( e ) {}
		return v>=0 ? v & $0 : 0;
	} , (1<<HUNT_GROUP)-1 );
	return ( Group>>kind )&1;
}

void AutoHunt_GroupFlip( int kind )
{
	AutoHunt_Group( kind );
	Group ^= 1<<kind;
	EM_ASM({ try { localStorage.setItem( 'ptHuntGroup' , $0 ); } catch( e ) {} } , Group );
}

int AutoHunt_Joins() { return On && AutoHunt_Group( 0 ) && !InterfaceParty.PartyMemberCount; }

static int DropKind( DWORD code )
{
	switch( code&sinITEM_MASK2 ) {
	case sinGG1: return 0;
	case sinOS1: case sinFO1: return 4;
	case sinGP1: case sinGP2: return 5;
	case sinOA1: case sinOA2: case sinOM1: case sinOR1: case sinOR2: return 3;
	}
	switch( code&sinITEM_MASK1 ) {
	case sinPM1&sinITEM_MASK1: return 1;
	case sinWA1&sinITEM_MASK1: case sinDA1&sinITEM_MASK1: return 2;
	}
	return 6;
}

// stop going after the monster; a walk the player started by hand goes on
static void Leave()
{
	if ( Prey && lpCharMsTrace==Prey ) CancelAttack();
	if ( Prey && !MsTraceMode && !MouseButton[0] ) lpCurPlayer->MoveFlag = FALSE;
	Prey = 0;
	Chosen = 0;
}

static void LeaveLoot()
{
	if ( Loot && lpMsTraceItem==Loot ) {
		CancelAttack();
		lpCurPlayer->MoveFlag = FALSE;
	}
	Loot = 0;
}

void AutoHunt_Set( int on )
{
	if ( !lpCurPlayer || on==On ) return;
	On = on;
	if ( Following ) AutoWalk_Cancel();
	Following = FollowTries = 0;
	FollowNext = 0;
	if ( On ) {
		AutoWalk_Cancel();
		Owner = lpCurPlayer->dwObjectSerial;
		Prey = 0;
		PotWait = 0;
		Loot = 0;
		LootWait = 0;
		BagUntil = 0;
		GoldUntil = 0;
		NoPotion = 0;
		Alone = 0;
		Refused = sinOverWeightCnt;
		ZeroMemory( SkipUntil , sizeof(SkipUntil) );
		ZeroMemory( SkillWait , sizeof(SkillWait) );
		ZeroMemory( Tried , sizeof(Tried) );
	}
	else {
		Leave();
		LeaveLoot();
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

// for the window: what it is doing, or why it is not
const char *AutoHunt_Status()
{
	if ( !On ) return "Pausada";
	if ( Following ) return "Indo at\351 o l\355der do grupo";
	if ( AutoWalk_Active() ) return "Em espera: indo at\351 o destino";
	if ( cTrade.OpenFlag ) return "Em espera: troca aberta";
	if ( lpCurPlayer && lpCurPlayer->OnStageField>=0 && StageField[ lpCurPlayer->OnStageField ]->State==FIELD_STATE_VILLAGE ) return "Ligada: come\347a ao sair da cidade";
	if ( Alone ) return "Ligada: nenhum monstro por perto";
	if ( AutoHunt_Pot( 0 ) && !FindPotion( sinPL1 ) ) return "Ca\347ando: sem po\347\365es de HP";
	if ( cInvenTory.OpenFlag ) return "Ca\347ando: invent\341rio aberto, sem coletar";
	if ( BagUntil>dwPlayTime ) return "Ca\347ando: bolsa cheia, coletando s\363 gold";
	if ( GoldUntil>dwPlayTime ) return "Ca\347ando: limite de gold atingido";
	return "Ca\347ando";
}

static void Drink()
{
	static const DWORD CODE[HUNT_POTS] = { sinPL1 , sinPS1 , sinPM1 };
	int		have[HUNT_POTS] = { sinGetLife() , sinGetStamina() , sinGetMana() };
	int		full[HUNT_POTS] = { sinChar->Life[1] , sinChar->Stamina[1] , sinChar->Mana[1] };
	sITEM	*item;

	if ( PotWait>0 ) { PotWait--; return; }
	if ( cTrade.OpenFlag || ( MouseItem.Flag && MouseItem.Class==ITEM_CLASS_POTION ) ) return;		// potions are being moved
	for( int kind=0;kind<HUNT_POTS;kind++ ) {
		if ( have[kind]*100>=full[kind]*AutoHunt_Pot( kind ) ) continue;
		item = FindPotion( CODE[kind] );
		if ( kind==0 && !item && !NoPotion ) {
			static char text[] = "Auto Ca\347a: sem po\347\365es de HP";
			cMessageBox.ShowMessageEvent( text );
			AddChatBuff( text , 0 );
		}
		if ( kind==0 ) NoPotion = !item;		// once, until there are some again
		if ( !item ) continue;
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

static int Between( int x1 , int z1 , int x2 , int z2 )
{
	double x = ( x1-x2 )/(double)fONE , z = ( z1-z2 )/(double)fONE;
	return (int)sqrt( x*x+z*z );
}

static int Distance( smCHAR *lpChar ) { return Between( lpChar->pX , lpChar->pZ , lpCurPlayer->pX , lpCurPlayer->pZ ); }

// How many monsters stand around a character (itself included, when it is one)
static int Crowd( smCHAR *lpAt , int range )
{
	int count = 0;

	for( int cnt=0;cnt<OTHER_PLAYER_MAX;cnt++ ) {
		smCHAR *lpChar = &chrOtherPlayer[cnt];
		if ( Alive( lpChar ) && abs( lpChar->pY-lpAt->pY )<=HEIGHT_MAX && Between( lpChar->pX , lpChar->pZ , lpAt->pX , lpAt->pZ )<=range ) count++;
	}
	return count;
}

// chosen, and the game would let it be cast now (weapon, mana, stamina, its gauge)
static int Ready( int index , int kind )
{
	return AutoHunt_SkillKind( index )==kind && AutoHunt_SkillUse( index ) && SkillWait[index]<=dwPlayTime &&
		sinCheckSkillUseOk( &sinSkill.UseSkill[index] );
}

// The later tiers go first. The caller attacks with it as if it were on a mouse button
sSKILL *AutoHunt_Skill()
{
	Chosen = 0;
	if ( !On || !Prey || lpCharMsTrace!=Prey ) return 0;
	for( int cnt=SIN_TIER5_FIRST-1;cnt>0;cnt-- ) {
		if ( !Ready( cnt , HUNT_SKILL_TARGET ) || Crowd( Prey , CROWD_RANGE )<AutoHunt_SkillUse( cnt ) ) continue;
		Chosen = cnt;
		return &sinSkill.UseSkill[cnt];
	}
	return 0;
}

// what the right button does with nobody under the mouse
static int Cast( int index , DWORD wait )
{
	smCHAR	*under = lpCharSelPlayer;
	int		done;

	lpCharSelPlayer = 0;
	done = OpenPlaySkill( &sinSkill.UseSkill[index] );
	lpCharSelPlayer = under;
	SkillWait[index] = dwPlayTime+( done ? wait : 3000 );
	return done;
}

// two buffs that cancel each other (SwitchSkill, Tempskron.cpp)
static int Rivals( DWORD a , DWORD b )
{
	extern DWORD sinSkillswitchCODE[10][10];
	int		row , cnt , found;

	if ( !a || !b || a==b ) return FALSE;
	for( row=0;row<10;row++ ) {
		for( found=0,cnt=0;cnt<10;cnt++ )
			if ( sinSkillswitchCODE[row][cnt]==a || sinSkillswitchCODE[row][cnt]==b ) found++;
		if ( found==2 ) return TRUE;
	}
	return FALSE;
}

// a chosen buff that an earlier chosen one shuts out
int AutoHunt_SkillClash( int index )
{
	if ( AutoHunt_SkillKind( index )!=HUNT_SKILL_BUFF || !AutoHunt_SkillUse( index ) ) return FALSE;
	for( int cnt=1;cnt<index;cnt++ )
		if ( AutoHunt_SkillKind( cnt )==HUNT_SKILL_BUFF && AutoHunt_SkillUse( cnt ) && Rivals( sinSkill.UseSkill[cnt].CODE , sinSkill.UseSkill[index].CODE ) ) return TRUE;
	return FALSE;
}

// already on, or a rival is: casting it would end that one, and so on for ever
static int BuffOn( DWORD code )
{
	for( int cnt=1;cnt<SIN_TIER5_FIRST;cnt++ ) {
		DWORD other = sinSkill.UseSkill[cnt].CODE;
		if ( ( other==code || Rivals( other , code ) ) && cSkill.SearchContiueSkill( other ) ) return TRUE;
	}
	return FALSE;
}

static int CastBuff()
{
	for( int cnt=1;cnt<SIN_TIER5_FIRST;cnt++ )
		if ( Ready( cnt , HUNT_SKILL_BUFF ) && !BuffOn( sinSkill.UseSkill[cnt].CODE ) && Cast( cnt , BUFF_MS ) ) return TRUE;
	return FALSE;
}

static int CastAround()
{
	for( int cnt=SIN_TIER5_FIRST-1;cnt>0;cnt-- )
		if ( Ready( cnt , HUNT_SKILL_AROUND ) && Crowd( lpCurPlayer , AROUND_RANGE )>=AutoHunt_SkillUse( cnt ) && Cast( cnt , 0 ) ) return TRUE;
	return FALSE;
}

// Go for the nearest item of a chosen kind, as a click on it does
static int SeekLoot()
{
	int		cnt , skip , dist , best = 0;

	// with the inventory open the game puts the item on the mouse
	if ( cInvenTory.OpenFlag || MouseItem.Flag || CheckRecvTrnsItemQue()!=TRUE ) return FALSE;
	if ( sinOverWeightCnt>Refused ) BagUntil = dwPlayTime+BAG_MS;		// the last one did not fit and went back to the ground
	Refused = sinOverWeightCnt;
	for( cnt=0;cnt<DISP_ITEM_MAX;cnt++ ) {
		scITEM *item = &scItems[cnt];
		if ( !item->Flag || !AutoHunt_Drop( DropKind( item->ItemCode ) ) || abs( item->pY-lpCurPlayer->pY )>HEIGHT_MAX ) continue;
		if ( BagUntil>dwPlayTime && DropKind( item->ItemCode )!=0 ) continue;
		if ( DropKind( item->ItemCode )==0 && !cInvenTory.CheckMoneyLimit( atoi( item->szName ) , TRUE ) ) { GoldUntil = dwPlayTime+SKIP_MS; continue; }
		dist = Between( item->pX , item->pZ , lpCurPlayer->pX , lpCurPlayer->pZ );
		if ( dist>LOOT_RANGE || ( Loot && dist>=best ) ) continue;
		for( skip=0;skip<LOOT_SKIP;skip++ )
			if ( Tried[skip].until>dwPlayTime && Tried[skip].x==item->pX && Tried[skip].z==item->pZ ) break;
		if ( skip<LOOT_SKIP ) continue;
		Loot = item;
		best = dist;
	}
	if ( !Loot ) return FALSE;
	for( skip=0;skip<LOOT_SKIP;skip++ )
		if ( Tried[skip].x==Loot->pX && Tried[skip].z==Loot->pZ ) break;
	if ( skip<LOOT_SKIP ) Tried[skip].until = dwPlayTime+BAG_MS;		// still there after a try: the game refuses it
	else {
		Tried[SkipAt].x = Loot->pX;
		Tried[SkipAt].z = Loot->pZ;
		Tried[SkipAt].until = dwPlayTime+SKIP_MS;
		SkipAt = ( SkipAt+1 )%LOOT_SKIP;
	}
	CancelAttack();
	lpMsTraceItem = Loot;
	MsTraceMode = TRUE;
	MsTraceCount = 0;
	Near = best;
	Still = 0;
	return TRUE;
}

// the party's leader, when it is somebody else: where they are, and who when they are in sight
static int Leader( int *x , int *z , smCHAR **who )
{
	*who = 0;
	if ( !AutoHunt_Group( 1 ) || InterfaceParty.PartyMemberCount<2 ) return FALSE;
	hoPartyMember *lead = &InterfaceParty.PartyMember[0];
	if ( !lead->ChrCode || lead->ChrCode==lpCurPlayer->dwObjectSerial ) return FALSE;
	for( int cnt=0;cnt<OTHER_PLAYER_MAX;cnt++ ) {
		smCHAR *lpChar = &chrOtherPlayer[cnt];
		if ( !lpChar->Flag || lpChar->dwObjectSerial!=lead->ChrCode || lpChar->dwLastTransTime+DISPLAY_TRANS_TIME_OVER<dwPlayTime ) continue;
		*who = lpChar;
		*x = lpChar->pX;
		*z = lpChar->pZ;
		return TRUE;
	}
	*x = lead->CharacterPos.x;			// the server tells it every few seconds, in any area
	*z = lead->CharacterPos.z;
	return *x || *z;
}

static int WithinReach( smCHAR *lpChar )
{
	return Alive( lpChar ) && SkipUntil[lpChar-chrOtherPlayer]<=dwPlayTime && abs( lpChar->pY-lpCurPlayer->pY )<=HEIGHT_MAX;
}

// the monster the leader attacks
static smCHAR *LeaderPrey()
{
	int		x , z;
	smCHAR	*who , *prey;

	if ( !Leader( &x , &z , &who ) || !who ) return 0;
	prey = who->chrAttackTarget;
	if ( prey<chrOtherPlayer || prey>=chrOtherPlayer+OTHER_PLAYER_MAX || !WithinReach( prey ) ) return 0;
	return Between( prey->pX , prey->pZ , x , z )<=PREY_RANGE ? prey : 0;
}

// goes to the leader when they are far, to any area. TRUE: on the way
static int Follow()
{
	extern void sinMapWays();
	int		x , z , dist , moved;
	smCHAR	*who;

	if ( !Leader( &x , &z , &who ) ) {
		if ( Following ) AutoWalk_Cancel();
		Following = FollowTries = 0;
		return FALSE;
	}
	dist = Between( x , z , lpCurPlayer->pX , lpCurPlayer->pZ );
	if ( Following ) {
		if ( dist<FOLLOW_NEAR ) {
			AutoWalk_Cancel();
			Following = FollowTries = 0;
			return FALSE;
		}
		if ( !AutoWalk_Active() ) {				// no way, the player took over, or where the leader was
			Following = 0;
			if ( Between( FollowX , FollowZ , lpCurPlayer->pX , lpCurPlayer->pZ )>FOLLOW_NEAR ) {
				FollowTries++;
				FollowNext = dwPlayTime+FOLLOW_WAIT;
			}
		}
		else {
			moved = Between( x , z , FollowX , FollowZ );
			if ( moved<FOLLOW_STRAY || moved<dist/3 || dwPlayTime<FollowNext ) return TRUE;
		}
	}
	else if ( dist<FOLLOW_FAR || AutoWalk_Active() ) return FALSE;
	if ( dwPlayTime<FollowNext || cTrade.OpenFlag || MouseButton[0] || MouseButton[1] ) return Following;
	sinMapWays();
	if ( !EM_ASM_INT({ return window.ptGuide && window.ptGuide.follow ? window.ptGuide.follow( UTF8ToString($0) , $1 , $2 , $3 , $4 , UTF8ToString($5) , $6 ) : 0; } ,
			StageField[ lpCurPlayer->OnStageField ]->szNameMap , lpCurPlayer->pX>>FLOATNS , lpCurPlayer->pZ>>FLOATNS ,
			x>>FLOATNS , z>>FLOATNS , InterfaceParty.PartyMember[0].Name , FollowTries ) ) {
		if ( Following ) return TRUE;			// the way it already goes
		FollowTries++;
		FollowNext = dwPlayTime+FOLLOW_WAIT;
		return FALSE;
	}
	Leave();
	LeaveLoot();
	Following = TRUE;
	FollowX = x;
	FollowZ = z;
	FollowNext = dwPlayTime+FOLLOW_MS;
	AutoWalk_Start();
	return TRUE;
}

static void Seek()
{
	int		cnt , dist , best = 0 , x , z;
	smCHAR	*who;
	int		led = Leader( &x , &z , &who );

	Prey = LeaderPrey();
	if ( Prey ) best = Distance( Prey );
	else
	for( cnt=0;cnt<OTHER_PLAYER_MAX;cnt++ ) {
		smCHAR *lpChar = &chrOtherPlayer[cnt];
		if ( !WithinReach( lpChar ) || ( led && Between( lpChar->pX , lpChar->pZ , x , z )>PREY_RANGE ) ) continue;
		dist = Distance( lpChar );
		if ( Prey && dist>=best ) continue;
		Prey = lpChar;
		best = dist;
	}
	Alone = !Prey;
	if ( !Prey ) return;
	// what a Shift+click on it does
	CancelAttack();
	SelMouseButton = 3;			// neither button: AutoHunt_Skill() tells the skill
	lpCharMsTrace = Prey;
	MsTraceMode = TRUE;
	MsTraceCount = 0;
	AttAutoCont = TRUE;
	Near = best;
	Still = 0;
}

void AutoHunt_Main()
{
	int		state , busy;

	if ( !On || !lpCurPlayer || !lpCurPlayer->MotionInfo ) return;
	state = lpCurPlayer->MotionInfo->State;
	if ( lpCurPlayer->dwObjectSerial!=Owner || state==CHRMOTION_STATE_DEAD || sinGetLife()<=0 ) { AutoHunt_Set( 0 ); return; }
	if ( lpCurPlayer->PlayStunCount || lpCurPlayer->OnStageField<0 ) return;
	Drink();
	if ( Follow() ) return;
	if ( AutoWalk_Active() ) { Prey = 0; Loot = 0; return; }			// "Ir até aqui" goes first
	if ( cTrade.OpenFlag || StageField[ lpCurPlayer->OnStageField ]->State==FIELD_STATE_VILLAGE ) { Leave(); LeaveLoot(); return; }

	busy = state!=CHRMOTION_STATE_STAND && state!=CHRMOTION_STATE_WALK && state!=CHRMOTION_STATE_RUN;
	if ( !busy && !MouseButton[0] && !MouseButton[1] && ( Prey || Loot || !lpCurPlayer->MoveFlag ) && CastBuff() ) return;

	if ( Loot && cInvenTory.OpenFlag ) LeaveLoot();		// it would end up on the mouse
	if ( Loot ) {
		if ( MsTraceMode && lpMsTraceItem==Loot ) {
			int dist = Between( Loot->pX , Loot->pZ , lpCurPlayer->pX , lpCurPlayer->pZ );
			if ( busy || dist<Near-12 ) { Near = dist; Still = 0; }
			else if ( ++Still>CHASE_TICKS ) LeaveLoot();		// out of reach
			return;
		}
		Loot = 0;								// picked up, gone, or the player clicked something else
		LootWait = LOOT_TICKS;
	}

	if ( Prey && MsTraceMode && lpCharMsTrace==Prey ) {
		if ( state==CHRMOTION_STATE_ATTACK || state==CHRMOTION_STATE_SKILL || state==CHRMOTION_STATE_EAT ) { Still = 0; Near = Distance( Prey ); return; }
		if ( !busy && CastAround() ) return;
		smCHAR *both = busy ? 0 : LeaderPrey();
		if ( both && both!=Prey ) { Seek(); return; }		// the leader turned to another one
		int dist = Distance( Prey );
		if ( dist<Near-12 ) { Near = dist; Still = 0; }
		else if ( ++Still==CHASE_TICKS/2 && Chosen ) SkillWait[Chosen] = dwPlayTime+SKIP_MS;		// it does not come out: attack without it
		else if ( Still>CHASE_TICKS ) {
			SkipUntil[Prey-chrOtherPlayer] = dwPlayTime+SKIP_MS;
			Leave();
		}
		return;
	}
	if ( Prey ) {												// dead, or the player clicked something else
		Leave();
		ReadDrops();
		if ( Drops ) LootWait = DROP_TICKS;
	}
	if ( MsTraceMode || MouseButton[0] || MouseButton[1] || lpCurPlayer->MoveFlag ) return;		// by hand
	if ( busy ) return;
	if ( LootWait>0 ) { LootWait--; return; }
	if ( !SeekLoot() ) Seek();
}

#endif
