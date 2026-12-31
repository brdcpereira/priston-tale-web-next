// AutoWalk.cpp - "Ir até aqui" (web client): walks the player to a point picked on the
// Mapa Guia. A search over a grid (A*), stepping with the same collision test the walk itself
// uses, finds the way around walls; the player is then steered from corner to corner.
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
#define NODE_MAX		( Cell==CELL_FINE ? 50000 : 120000 )		// the fine one is only for near things: keep the wait short
#define SEARCH_MS		6.0
#define ARRIVE			40			// this near the target is there
#define LOOK_AHEAD		448			// length of the way looked at for a straight line

struct NODE { short ix , iz; int y , parent; float g , h; bool closed; };		// y: fixed point

enum { WALK_OFF , WALK_SEARCH , WALK_GO };

static int		State = WALK_OFF;
static int		TargetX , TargetZ;							// game units
static int		OrgX , OrgZ;								// fixed point: grid origin
static int		Best , Replans , Cell;
static std::vector<NODE>	Nodes;
static std::unordered_map<long long,int>	Index;
typedef std::pair<float,int>	OPEN;
static std::priority_queue< OPEN , std::vector<OPEN> , std::greater<OPEN> >	Open;
static std::vector<POINT3D>	Way;
static size_t	WayPos , WayAim;
static int		LastX , LastZ , StillTicks , LogTicks;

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
	Open = decltype(Open)();
}

static void Stop( int what )
{
	Clear();
	if ( lpCurPlayer ) {
		lpCurPlayer->MoveFlag = FALSE;
		if ( lpCurPlayer->MotionInfo && ( lpCurPlayer->MotionInfo->State==CHRMOTION_STATE_WALK || lpCurPlayer->MotionInfo->State==CHRMOTION_STATE_RUN ) )
			lpCurPlayer->SetMotionFromCode( CHRMOTION_STATE_STAND );
	}
	Tell( what );
}

void AutoWalk_Cancel()
{
	if ( State!=WALK_OFF ) Stop( 0 );
}

// One collision test like smCHAR::MoveAngle2's, but only straight ahead counts (a slide along a
// wall would end somewhere else), and falls do not. Moves *p on success.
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
	if ( !ok || p->y-best.y>drop*fONE ) return false;
	*p = best;
	return true;
}

// The same over one TEST. Steps are climbed 10 at a time and a real stride is about 2 long, so
// what fails at once (a steep stairway) is tried again in strides.
static bool Step( POINT3D *p , int angle , int dist )
{
	POINT3D	to = *p;

	if ( Try( p , angle , dist , DROP_MAX ) ) return true;
	for( int cnt=0;cnt<4;cnt++ )
		if ( !Try( &to , angle , dist/4 , DROP_STRIDE ) ) return false;
	*p = to;
	return true;
}

// Whether the player can go straight from one point to the other
static bool Straight( POINT3D from , const POINT3D &to )
{
	int		angle = GetRadian2D( from.x>>FLOATNS , from.z>>FLOATNS , to.x>>FLOATNS , to.z>>FLOATNS );
	double	dx = to.x-from.x , dz = to.z-from.z;
	int		n = (int)( sqrt( dx*dx+dz*dz )/( TEST*fONE ) );

	for( int cnt=0;cnt<n;cnt++ )
		if ( !Step( &from , angle , TEST*fONE ) ) return false;
	return abs( from.y-to.y )<48*fONE;
}

static float Far( int ix , int iz )
{
	float dx = (float)( (OrgX>>FLOATNS)+ix*Cell-TargetX ) , dz = (float)( (OrgZ>>FLOATNS)+iz*Cell-TargetZ );
	return sqrtf( dx*dx+dz*dz );
}

static long long Key( int ix , int iz , int y )
{
	return ( (long long)( ix&0xFFFF )<<32 ) | ( (long long)( iz&0xFFFF )<<16 ) | ( ( y>>FLOATNS>>6 )&0xFFFF );	// floors 64 apart are different places
}

static void Add( int ix , int iz , int y , int parent , float g )
{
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
		Nodes.push_back( { (short)ix , (short)iz , y , parent , g , Far( ix , iz ) , false } );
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
	// as near as it gets: the point may be inside a wall or a tree
	if ( Nodes[Best].h>ARRIVE && Nodes[0].h-Nodes[Best].h<64 ) { Stop( 2 ); return; }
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
	static const int DX[8] = { 0 , 1 , 1 , 1 , 0 , -1 , -1 , -1 } , DZ[8] = { 1 , 1 , 0 , -1 , -1 , -1 , 0 , 1 };
	double	end = emscripten_get_now()+SEARCH_MS;

	while( emscripten_get_now()<end ) {
		if ( Open.empty() || Nodes.size()>NODE_MAX ) { EndSearch(); return; }
		int n = Open.top().second;
		Open.pop();
		if ( Nodes[n].closed ) continue;
		Nodes[n].closed = true;
		if ( Nodes[n].h<Nodes[Best].h ) Best = n;
		if ( Nodes[n].h<=ARRIVE ) { EndSearch(); return; }
		for( int dir=0;dir<8;dir++ ) {
			int		ix = Nodes[n].ix+DX[dir] , iz = Nodes[n].iz+DZ[dir] , cnt;
			float	len = DX[dir] && DZ[dir] ? Cell*1.4142f : Cell;
			POINT3D	p = { OrgX+Nodes[n].ix*Cell*fONE , Nodes[n].y , OrgZ+Nodes[n].iz*Cell*fONE };
			for( cnt=0;cnt<Cell/TEST;cnt++ )
				if ( !Step( &p , dir*ANGLE_45 , (int)( len*fONE*TEST/Cell ) ) ) break;
			if ( cnt==Cell/TEST ) Add( ix , iz , p.y , n , Nodes[n].g+len );
		}
	}
}

static void Replan()
{
	if ( ++Replans>3 ) Stop( 2 );
	else StartSearch();
}

static void Go()
{
	smCHAR	*me = lpCurPlayer;
	POINT3D	pos = { me->pX , me->pY , me->pZ };

	// the next corner reached: aim at the farthest point of the way in a straight line
	double	dx = Way[WayAim].x-me->pX , dz = Way[WayAim].z-me->pZ;
	if ( dx*dx+dz*dz<(double)(14*fONE)*(14*fONE) ) {
		WayPos = WayAim;
		if ( WayPos+1>=Way.size() ) { Stop( 3 ); return; }
		size_t ahead = WayPos+LOOK_AHEAD/Cell;
		if ( ahead>=Way.size() ) ahead = Way.size()-1;
		while( ahead>WayPos+1 && !Straight( pos , Way[ahead] ) ) ahead -= ahead>WayPos+4 ? 3 : 1;
		WayAim = ahead;
	}

	// thrown elsewhere (portal, scroll): the way is no good any more
	if ( abs( me->pX-LastX )>400*fONE || abs( me->pZ-LastZ )>400*fONE ) { Stop( 0 ); return; }
	if ( abs( me->pX-LastX )+abs( me->pZ-LastZ )>12*fONE ) {
		LastX = me->pX;
		LastZ = me->pZ;
		StillTicks = 0;
	}
	else if ( ++StillTicks>70 ) { Replan(); return; }		// a second in place: something is in the way

	me->Angle.y = GetRadian2D( me->pX>>FLOATNS , me->pZ>>FLOATNS , Way[WayAim].x>>FLOATNS , Way[WayAim].z>>FLOATNS )&ANGCLIP;
	me->MoveFlag = TRUE;
}

void AutoWalk_Start( int x , int z )
{
	if ( !lpCurPlayer || !lpCurPlayer->Pattern || lpCurPlayer->OnStageField<0 ) return;
	CancelAttack();
	lpCurPlayer->MoveFlag = FALSE;
	TargetX = x;
	TargetZ = z;
	Replans = 0;
	Cell = CELL_WIDE;
	StartSearch();
	Tell( 1 );
}

void AutoWalk_Main()
{
	if ( State==WALK_OFF ) return;
	if ( !lpCurPlayer || !lpCurPlayer->MotionInfo || lpCurPlayer->MotionInfo->State==CHRMOTION_STATE_DEAD || lpCurPlayer->OnStageField<0 ) { Stop( 0 ); return; }
	if ( lpCurPlayer->PlayStunCount || lpCurPlayer->MotionInfo->State>=0x100 ) { StillTicks = 0; return; }		// hit, stunned, drinking: goes on after it
	if ( State==WALK_SEARCH ) Search();
	else Go();
}

#endif
