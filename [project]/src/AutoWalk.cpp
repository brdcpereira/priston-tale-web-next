// AutoWalk.cpp - "Ir até aqui" (web client): walks the player to a point picked on the
// Mapa Guia. A search over a grid (A*), stepping with the same collision test the walk itself
// uses, finds the way around walls; the player is then steered from corner to corner.
//
// A place in another area is reached in legs, from exit to exit. The page knows the exits
// (web\guide.js "trip", data\guide\exits.json) and tells the next leg; the area it is in may still
// be loading when the player gets there.
//
// The search is spread over the game's ticks, SEARCH_MS at a time, so the picture never stops.
// sinMain.cpp starts it and handles Esc; Winmain.cpp's SetMousePlay cancels it on a click;
// PlayPat3D calls AutoWalk_Main() just before the player's own Main().
#ifdef PT_WEB

#include <emscripten.h>
#include <math.h>
#include <algorithm>
#include <queue>
#include <unordered_map>
#include <vector>

#include "smlib3d\\smd3d.h"
#include "smwsock.h"
#include "character.h"
#include "playmain.h"
#include "field.h"
#include "AutoWalk.h"

#define CELL_WIDE		32			// grid, in game units: this one first,
#define CELL_FINE		16			// and this one when no way was found (narrow doors)
#define TEST			8			// between two collision tests
#define DROP_MAX		30			// going down more than this in one test is a fall
#define DROP_STRIDE		12			// and in one stride
#define STRIDE			477			// how far the player goes in a tick (fixed point)
#define FALL_MAX		150			// a jump down that does no harm (character.cpp: over 200 does),
#define FALL_COST		600.0f		// taken only when the way around is longer than this
#define BAD_RADIUS		40			// where the player got stuck: the next way keeps off it
#define BAD_COST		800.0f
#define NODE_MAX		( Cell==CELL_FINE ? 50000 : 120000 )		// the fine one is only for near things: keep the wait short
#define SEARCH_MS		6.0
#define ARRIVE			40			// this near the target is there
#define LOOK_AHEAD		448			// length of the way looked at for a straight line
#define NEAR_PASSAGE	640			// good enough to walk on into the next area
#define NEAR_PORTAL		56			// the portals take whoever is within 64
#define WAIT_LOAD		2100		// ticks for the next area to load (30 s)
#define WAIT_PORTAL		560			// ticks for a portal to take the player (8 s)

struct NODE { short ix , iz; int y , parent; float g , h; bool closed; };		// y: fixed point

enum { WALK_OFF , WALK_LOAD , WALK_SEARCH , WALK_GO , WALK_PORTAL };
enum { LEG_NONE , LEG_POINT , LEG_PASSAGE , LEG_PORTAL , LEG_DONE };		// what ptGuide.leg answers
enum { FROM_START , FROM_EXIT , FROM_BLOCKED };								// and what it is asked

static int		State = WALK_OFF;
static int		TargetX , TargetZ;							// game units
static int		TargetY;									// and the height, where it matters: a portal may be under a roof. 0: any
static int		OrgX , OrgZ;								// fixed point: grid origin
static int		Best , Replans , Cell;
static int		Leg , WaitTicks;
static std::vector<NODE>	Nodes;
static std::unordered_map<long long,int>	Index;
typedef std::pair<float,int>	OPEN;
static std::priority_queue< OPEN , std::vector<OPEN> , std::greater<OPEN> >	Open;
static std::vector<POINT3D>	Way;
static std::vector<POINT3D>	Bad;
static size_t	WayPos , WayAim;
static int		LastX , LastZ , StillTicks , LogTicks;
static int		TalkTo;										// the walk is to an NPC: talks to them on arrival

static void Tell( int what )		// what the page shows: 0 nothing, 1 walking, 2 no way, 3 arrived
{
	EM_ASM({ if ( window.ptWalk ) window.ptWalk( $0 ); } , what );
}

int AutoWalk_Active() { return State!=WALK_OFF; }

static void Clear()
{
	State = WALK_OFF;
	Nodes.clear();
	Index.clear();
	Way.clear();
	Bad.clear();
	Open = decltype(Open)();
}

static void Halt()
{
	if ( !lpCurPlayer ) return;
	lpCurPlayer->MoveFlag = FALSE;
	if ( lpCurPlayer->MotionInfo && ( lpCurPlayer->MotionInfo->State==CHRMOTION_STATE_WALK || lpCurPlayer->MotionInfo->State==CHRMOTION_STATE_RUN ) )
		lpCurPlayer->SetMotionFromCode( CHRMOTION_STATE_STAND );
}

static void Stop( int what )
{
	Clear();
	Halt();
	Tell( what );
}

static void NextLeg( int from )
{
	Halt();
	Leg = EM_ASM_INT({ return window.ptGuide.leg( $0 , UTF8ToString($1) , $2 , $3 ); } , from ,
		StageField[ lpCurPlayer->OnStageField ]->szNameMap , lpCurPlayer->pX>>FLOATNS , lpCurPlayer->pZ>>FLOATNS );
	if ( Leg==LEG_NONE ) { Stop( 2 ); return; }
	if ( Leg==LEG_DONE ) { Stop( 3 ); return; }
	TargetX = EM_ASM_INT({ return window.ptGuide.goal[0]; });
	TargetZ = EM_ASM_INT({ return window.ptGuide.goal[1]; });
	TargetY = 0;
	Replans = WaitTicks = 0;
	Bad.clear();
	Cell = CELL_WIDE;
	State = WALK_LOAD;
}

static void Blocked()		// no way to the target of this leg
{
	if ( Leg==LEG_POINT ) Stop( 2 );
	else NextLeg( FROM_BLOCKED );
}

static bool Loaded()		// the area this leg crosses
{
	for( int cnt=0;cnt<2;cnt++ )
		if ( StageField[cnt] && smGameStage[cnt] && smGameStage[cnt]->Head &&
			EM_ASM_INT({ return window.ptGuide.here( UTF8ToString($0) ); } , StageField[cnt]->szNameMap ) ) {
			for( int gate=0;Leg==LEG_PORTAL && gate<StageField[cnt]->WarpGateCount;gate++ ) {
				const sWARPGATE &warp = StageField[cnt]->WarpGate[gate];
				if ( warp.x>>FLOATNS==TargetX && warp.z>>FLOATNS==TargetZ ) TargetY = warp.y>>FLOATNS;
			}
			return true;
		}
	return false;
}

void AutoWalk_Cancel()
{
	if ( State!=WALK_OFF ) Stop( 0 );
}

// Within reach of a wing gate, which stops whoever steps on it and opens its window
static bool AtWingGate( const POINT3D &p )
{
	for( int cnt=0;cnt<2;cnt++ )
		for( int gate=0;StageField[cnt] && gate<StageField[cnt]->WarpGateCount;gate++ ) {
			const sWARPGATE &warp = StageField[cnt]->WarpGate[gate];
			int dx = ( p.x-warp.x )>>FLOATNS , dz = ( p.z-warp.z )>>FLOATNS , size = ( warp.size>>FLOATNS )+12;
			if ( warp.SpecialEffect==2 && abs( dx )<size && abs( dz )<size && dx*dx+dz*dz<size*size ) return true;
		}
	return false;
}

// One collision test like smCHAR::MoveAngle2's, but only straight ahead counts (a slide along a
// wall would end somewhere else), and falls and wing gates do not. Moves *p on success.
static bool Try( POINT3D *p , int angle , int dist , int drop )
{
	POINT3D	Angle = { 0 , angle&ANGCLIP , 0 } , to , best;
	bool	ok = false;

	for( int cnt=0;cnt<2;cnt++ ) {
		if ( !smGameStage[cnt] || !StageField[cnt] || StageField[cnt]->LimitLevel>lpCurPlayer->smCharInfo.Level ) continue;
		if ( smGameStage[cnt]->CheckNextMove( p , &Angle , &to , dist , lpCurPlayer->Pattern->SizeWidth , lpCurPlayer->Pattern->SizeHeight , 0 )!=1 ) continue;
		if ( !ok || to.y>best.y ) best = to;
		ok = true;
	}
	if ( !ok || p->y-best.y>drop*fONE || ( AtWingGate( best ) && !AtWingGate( *p ) ) ) return false;
	*p = best;
	return true;
}

// The same over one TEST. Steps are climbed 10 at a time, so what fails at once (a steep
// stairway) is tried again in the player's own strides.
static bool Step( POINT3D *p , int angle , int dist )
{
	POINT3D	to = *p;

	if ( Try( p , angle , dist , DROP_MAX ) ) return true;
	for( ;dist>0;dist-=STRIDE )
		if ( !Try( &to , angle , dist<STRIDE ? dist : STRIDE , DROP_STRIDE ) ) return false;
	*p = to;
	return true;
}

// Whether the player can go straight from one point to the other
static bool Straight( POINT3D from , const POINT3D &to )
{
	int		angle = GetRadian2D( from.x>>FLOATNS , from.z>>FLOATNS , to.x>>FLOATNS , to.z>>FLOATNS );
	double	dx = to.x-from.x , dz = to.z-from.z;
	int		n = (int)( sqrt( dx*dx+dz*dz )/STRIDE );

	for( int cnt=0;cnt<n;cnt++ )
		if ( !Try( &from , angle , STRIDE , DROP_STRIDE ) ) return false;
	return abs( from.y-to.y )<48*fONE;
}

static float Far( int ix , int iz , int y )
{
	float dx = (float)( (OrgX>>FLOATNS)+ix*Cell-TargetX ) , dz = (float)( (OrgZ>>FLOATNS)+iz*Cell-TargetZ );
	int   dy = TargetY ? abs( ( y>>FLOATNS )-TargetY )-24 : 0;		// the portals take whoever is within 32
	return sqrtf( dx*dx+dz*dz )+( dy>0 ? dy : 0 );
}

static long long Key( int ix , int iz , int y )
{
	return ( (long long)( ix&0xFFFF )<<32 ) | ( (long long)( iz&0xFFFF )<<16 ) | ( ( y>>FLOATNS>>6 )&0xFFFF );	// floors 64 apart are different places
}

static void Add( int ix , int iz , int y , int parent , float g )
{
	for( const POINT3D &bad : Bad )
		if ( abs( ( ( OrgX-bad.x )>>FLOATNS )+ix*Cell )<BAD_RADIUS && abs( ( ( OrgZ-bad.z )>>FLOATNS )+iz*Cell )<BAD_RADIUS ) { g += BAD_COST; break; }
	long long	key = Key( ix , iz , y );
	auto		it = Index.find( key );
	int			n;

	if ( it!=Index.end() ) {
		n = it->second;
		if ( Nodes[n].closed || Nodes[n].g<=g ) return;
		Nodes[n].g = g;
		Nodes[n].parent = parent;
		Nodes[n].y = y;
	}
	else {
		n = (int)Nodes.size();
		Nodes.push_back( { (short)ix , (short)iz , y , parent , g , Far( ix , iz , y ) , false } );
		Index[key] = n;
	}
	Open.push( OPEN( Nodes[n].g+Nodes[n].h*( Cell==CELL_FINE ? 2.5f : 1.4f ) , n ) );		// leans to the target: faster, nearly as short
}

static void StartSearch()
{
	Nodes.clear();
	Index.clear();
	Way.clear();
	Open = decltype(Open)();
	OrgX = lpCurPlayer->pX;
	OrgZ = lpCurPlayer->pZ;
	Best = 0;
	State = WALK_SEARCH;
	Add( 0 , 0 , lpCurPlayer->pY , -1 , 0 );
}

static void EndSearch()
{
	if ( Nodes[Best].h>ARRIVE && Cell==CELL_WIDE ) {
		Cell = CELL_FINE;
		StartSearch();
		return;
	}
	if ( Leg!=LEG_POINT ) {
		if ( Nodes[Best].h>( Leg==LEG_PORTAL ? NEAR_PORTAL : NEAR_PASSAGE ) ) { Blocked(); return; }
	}
	// as near as it gets: the point may be inside a wall or a tree
	else if ( Nodes[Best].h>ARRIVE && Nodes[0].h-Nodes[Best].h<64 ) { Stop( 2 ); return; }
	for( int n=Best;n>=0;n=Nodes[n].parent ) {
		POINT3D p = { OrgX+Nodes[n].ix*Cell*fONE , Nodes[n].y , OrgZ+Nodes[n].iz*Cell*fONE };
		Way.push_back( p );
	}
	std::reverse( Way.begin() , Way.end() );
	WayPos = WayAim = 0;
	StillTicks = 0;
	LastX = lpCurPlayer->pX;
	LastZ = lpCurPlayer->pZ;
	State = WALK_GO;
}

static void Search()
{
	static const int DX[16] = { 0 , 1 , 1 , 1 , 0 , -1 , -1 , -1 , 1 , 2 , 2 , 1 , -1 , -2 , -2 , -1 } ,
					 DZ[16] = { 1 , 1 , 0 , -1 , -1 , -1 , 0 , 1 , 2 , 1 , -1 , -2 , -2 , -1 , 1 , 2 };
	double	end = emscripten_get_now()+SEARCH_MS;

	while( emscripten_get_now()<end ) {
		if ( Open.empty() || Nodes.size()>NODE_MAX ) { EndSearch(); return; }
		int n = Open.top().second;
		Open.pop();
		if ( Nodes[n].closed ) continue;
		Nodes[n].closed = true;
		if ( Nodes[n].h<Nodes[Best].h ) Best = n;
		if ( Nodes[n].h<=ARRIVE ) { EndSearch(); return; }
		for( int dir=0;dir<( Cell==CELL_FINE ? 16 : 8 );dir++ ) {		// some gates are passed only at a slant
			int		ix = Nodes[n].ix+DX[dir] , iz = Nodes[n].iz+DZ[dir] , cnt , falls = 0;
			int		angle = dir<8 ? dir*ANGLE_45 : GetRadian2D( 0 , 0 , DX[dir]*1000 , DZ[dir]*1000 ) , tests = Cell/TEST*( dir<8 ? 1 : 2 );
			float	len = Cell*sqrtf( (float)( DX[dir]*DX[dir]+DZ[dir]*DZ[dir] ) );
			POINT3D	p = { OrgX+Nodes[n].ix*Cell*fONE , Nodes[n].y , OrgZ+Nodes[n].iz*Cell*fONE };
			for( cnt=0;cnt<tests;cnt++ )
				if ( !Step( &p , angle , (int)( len*fONE/tests ) ) ) {
					if ( falls || !Try( &p , angle , (int)( len*fONE/tests ) , FALL_MAX ) ) break;
					falls = 1;
				}
			if ( cnt==tests ) Add( ix , iz , p.y , n , Nodes[n].g+len+falls*FALL_COST );
		}
	}
}

static void Replan()
{
	POINT3D	at = { lpCurPlayer->pX , 0 , lpCurPlayer->pZ };
	at.x += GetSin[ lpCurPlayer->Angle.y&ANGCLIP ]/32*3;		// what is in the way: 24 ahead
	at.z += GetCos[ lpCurPlayer->Angle.y&ANGCLIP ]/32*3;
	Bad.push_back( at );
	Halt();
	if ( ++Replans>6 ) Blocked();
	else StartSearch();
}

static bool Thrown()		// elsewhere: a portal, a scroll
{
	return abs( lpCurPlayer->pX-LastX )>400*fONE || abs( lpCurPlayer->pZ-LastZ )>400*fONE;
}

// What a click on the NPC at the target does: the player goes up to them and the talk opens
static bool Talk()
{
	extern int MsTraceMode , MsTraceCount , SelMouseButton , AttAutoCont;
	smCHAR	*npc = NULL;
	int		best = 96 , dist;

	for( int cnt=0;cnt<OTHER_PLAYER_MAX;cnt++ ) {
		smCHAR *lpChar = &chrOtherPlayer[cnt];
		if ( !lpChar->Flag || !lpChar->Pattern || lpChar->smCharInfo.State!=smCHAR_STATE_NPC ) continue;
		dist = std::max( abs( ( lpChar->pX>>FLOATNS )-TargetX ) , abs( ( lpChar->pZ>>FLOATNS )-TargetZ ) );
		if ( dist<best ) { best = dist; npc = lpChar; }
	}
	if ( !npc ) return false;
	CancelAttack();
	SelMouseButton = 1;
	AttAutoCont = FALSE;
	lpCharMsTrace = npc;
	MsTraceMode = TRUE;
	MsTraceCount = 0;
	return true;
}

static void Arrived()
{
	if ( Leg==LEG_POINT ) {
		bool talk = TalkTo && Talk();
		Clear();
		Halt();
		Tell( talk ? 0 : 3 );
	}
	else if ( Leg==LEG_PASSAGE ) NextLeg( FROM_EXIT );
	else {
		Halt();
		LastX = lpCurPlayer->pX;
		LastZ = lpCurPlayer->pZ;
		WaitTicks = 0;
		State = WALK_PORTAL;
	}
}

static void Go()
{
	smCHAR	*me = lpCurPlayer;
	POINT3D	pos = { me->pX , me->pY , me->pZ };

	if ( Thrown() ) {		// by the portal it was going to, or by something else: then the way is no good any more
		if ( Leg==LEG_PORTAL && abs( ( LastX>>FLOATNS )-TargetX )<200 && abs( ( LastZ>>FLOATNS )-TargetZ )<200 ) NextLeg( FROM_EXIT );
		else Stop( 0 );
		return;
	}

	// the next corner reached: aim at the farthest point of the way in a straight line
	double	dx = Way[WayAim].x-me->pX , dz = Way[WayAim].z-me->pZ;
	if ( dx*dx+dz*dz<(double)(14*fONE)*(14*fONE) ) {
		WayPos = WayAim;
		if ( WayPos+1>=Way.size() ) { Arrived(); return; }
		size_t ahead = WayPos+std::max( 1 , ( LOOK_AHEAD/Cell )>>Replans );		// got stuck: keeps closer to the way found
		if ( ahead>=Way.size() ) ahead = Way.size()-1;
		while( ahead>WayPos+1 && !Straight( pos , Way[ahead] ) ) ahead -= ahead>WayPos+4 ? 3 : 1;
		WayAim = ahead;
	}

	if ( abs( me->pX-LastX )+abs( me->pZ-LastZ )>12*fONE ) {
		LastX = me->pX;
		LastZ = me->pZ;
		StillTicks = 0;
	}
	else if ( ++StillTicks>70 ) { Replan(); return; }		// a second in place: something is in the way

	me->Angle.y = GetRadian2D( me->pX>>FLOATNS , me->pZ>>FLOATNS , Way[WayAim].x>>FLOATNS , Way[WayAim].z>>FLOATNS )&ANGCLIP;
	me->MoveFlag = TRUE;
}

void AutoWalk_Start( int talk )
{
	if ( !lpCurPlayer || !lpCurPlayer->Pattern || lpCurPlayer->OnStageField<0 ) return;
	CancelAttack();
	TalkTo = talk;
	Tell( 1 );
	NextLeg( FROM_START );
}

void AutoWalk_Main()
{
	if ( State==WALK_OFF ) return;
	if ( !lpCurPlayer || !lpCurPlayer->MotionInfo || lpCurPlayer->MotionInfo->State==CHRMOTION_STATE_DEAD ) { Stop( 0 ); return; }
	if ( State==WALK_LOAD && ++WaitTicks>WAIT_LOAD ) { Stop( 2 ); return; }
	if ( lpCurPlayer->OnStageField<0 ) {		// over nothing: right after a portal the ground is still loading
		if ( State!=WALK_LOAD && State!=WALK_PORTAL ) Stop( 0 );
		return;
	}
	if ( lpCurPlayer->PlayStunCount || lpCurPlayer->MotionInfo->State>=0x100 ) { StillTicks = 0; return; }		// hit, stunned, drinking: goes on after it
	switch( State ) {
	case WALK_LOAD:
		if ( Loaded() ) StartSearch();
		break;
	case WALK_SEARCH:
		Search();
		break;
	case WALK_GO:
		Go();
		break;
	case WALK_PORTAL:
		if ( Thrown() ) NextLeg( FROM_EXIT );
		else if ( ++WaitTicks>WAIT_PORTAL ) NextLeg( FROM_BLOCKED );
		break;
	}
}

#endif
