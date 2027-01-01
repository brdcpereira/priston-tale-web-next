/*----------------------------------------------------------------------------*
*	파일명 :  sinMain.cpp 
*	하는일 :  신바람 메인 
*	작성일 :  최종업데이트 12월 
*	적성자 :  박상열 
*-----------------------------------------------------------------------------*/	
#define _SINBARAM_TEST   //빌드시에는 항상 꺼준다 

#include "sinLinkHeader.h"
#include "..\\ptgfx\\ptgfx.h"
#ifdef PT_WEB
#include <emscripten.h>		// the Settings window talks to web\settings.js
#include "..\\AutoWalk.h"
#include "..\\AutoHunt.h"
#include "..\\field.h"		// the Mapa Guia reads the area and its gates
#endif

/*----------------------------------------------------------------------------*
*					         전역 변수 
*-----------------------------------------------------------------------------*/

smCHAR_INFO *sinChar;		 //캐릭터 정보 구조체 
smCHAR_INFO sinCharDisplay;  //캐릭터 정보 구조체 
int sinbaram_Stop = 0;


/////////////////////////
/*----------------------------------------------------------------------------*
*						  게임을 초기화한다	
*-----------------------------------------------------------------------------*/	
void sinInit()
{

	InitSub();					//서브메인 초기화 
	InitCursor();				//커서 이미지를 초기화한다 
	cItem.Init();				//아이템 초기화
	cSkill.Init();				//스킬창 초기화 
	cInvenTory.Init();			//인벤토리 초기화 
	cCharStatus.Init();			//캐릭터스테이터스 초기화 
	cInterFace.Init();			//인터페이스 초기화 
	cShop.Init();				//상점 초기화 
	cTrade.Init();
	cMessageBox.Init();			//메세지 박스 초기화 
	cSin3D.Init();				//신바람 3D
	cSinHelp.Init();			//신바람 도우미 초기화
	cSinWarpGate.Init();
	g_CreatePetSystem();
	cHelpPet.Init();
	cSinSod2.Init();
	
	// PC방 펫생성  박철호!!
	g_PCBang_CreatePetSystem(); 
	cPCBANGPet.Init();         


	//하군.. 
	chaSiege.init();
	chaQuest.init();
	chaPremiumitem.init();


	//ktj : 웹db용 임시설정함수.  =============================== start
	void web_DB_start();		//이전에 이미하기 때문에 안함.
	//web_DB_start();
	//ktj : 임시로 넣은것.
	void clanMENU_INIT(int setN);
	clanMENU_INIT(1);				//2번째 init
	//clanMENU_INIT(-1);			//이것은 임시
	//=========================================================== end


}
/*----------------------------------------------------------------------------*
*							 게임 메인(70프레임)							  *
*-----------------------------------------------------------------------------*/	
DWORD dwSinTime = 0;
void sinMain()
{

	sinMouseMain();				//마우스 클릭을 한번만 체크한다 
	sinKeyClickMain();			//키입력을 한번으로 제한한다 

//	sinProc(SINKEYDOWN);		//키입력이 있을때 	

	if(sinGetMouseButton(0) == TRUE)
			sinProc(SINLBUTTONDOWN);  //마우스 왼쪽 버튼  다운했을때 이벤트 
	if(sinGetMouseButton(1) == TRUE)	
			sinProc(SINRBUTTONDOWN);  //마우스 오른쪽 버튼 다운했을때 이벤트 

	if(MouseButtonUpEvent == SINLBUTTONUP){
		sinProc(SINLBUTTONUP);
		MouseButtonUpEvent = 0; //버튼 Up이벤트 초기화 

	}

	if(MouseButtonUpEvent == SINRBUTTONUP){
		sinProc(SINRBUTTONUP);
		MouseButtonUpEvent = 0; //버튼 Up이벤트 초기화 

	}

	sinProc(SINMOUSEMOVE);      //마우스를 움직였을때 

	
	MainSub();
	cItem.Main();
	cInterFace.Main();
	cSkill.Main();
	cInvenTory.Main();
	cCharStatus.Main();
	cShop.Main();
	cTrade.Main();
	cMessageBox.Main();
	//cSin3D.Main(); 우동동 호출 ioi
	cSinHelp.Main();
	cSinWarpGate.Main();
	cHelpPet.Main();
	cSinSod2.Main();

	//하군.. 
	chaSiege.Main();
	chaQuest.Main();
	chaPremiumitem.Main();

	//ktj : 임시로 넣은것.
	void ktj_imsi_clanMENU_Main();
	ktj_imsi_clanMENU_Main();

	ShowInterFace(); //각종 인터페이스를 보여준다 

	//박철호 : 2005-11-21 오후 8:59:05
	cPCBANGPet.Main();



	////// 이벤트를 정지해놓은것을 시간이 지나면 활성화해준다
	if(sinbaram_Stop){
		dwSinTime++;
		if(dwSinTime >= 3*70) sinbaram_Stop = 0;
	}
	else dwSinTime = 0;

}
/*----------------------------------------------------------------------------*
*							 이미지를 그린다 								  *
*-----------------------------------------------------------------------------*/
// The "Updates e Suporte" window. Its text is updates.txt (web\pre.js fetches it from
// beside the page): one block per update, newest first, blocks separated by an empty line.
// A block's first line is its title, a line starting with "- " is an item, any other one a
// section heading. It opens by itself when the newest title was not yet closed here.
#define	NOTICE_FILE			"updates.txt"
#define	NOTICE_SEEN_FILE	"notice_seen.txt"
#define	NOTICE_LINES		256
#define	NOTICE_UPDATES		32
#define	NOTICE_ROWS			64
#define	NOTICE_ROW_H		19
#define	NOTICE_NAME			"Updates e Suporte"
#define	NOTICE_SUPPORT		"Suporte (Beta)"		// nothing behind it yet
#define	NOTICE_OK			"ENTENDI"
#define	NOTICE_OLDER		"< Anterior"
#define	NOTICE_NEWER		"Mais novo >"

// drawn with the game's own window art, loaded by cSINSOD2::Init (the help/SoD windows)
extern int MatSod2Box[10];					// Help\box1..9 (a window in nine pieces) and Box_Line
extern LPDIRECTDRAWSURFACE4 lpbltr_ButtonBox;	// the leather button, 68x23
#define	NOTICE_BUTTON_H		23
#define	NOTICE_TEXT_IDLE	RGB(228,216,190)	// yellow under the pointer, like the game's OK/Cancel
extern int dsHudCenterX();						// Drawsub.cpp: the centred HUD's shift
#define	NOTICE_TEXT_HOVER	RGB(255,205,60)

struct sinNOTICE_ROW { const char *text; int len; int y; int kind; };	// kind: 0 heading, 1 item, 2 rest of an item

static char	sinNoticeText[NOTICE_LINES][200];
static int	sinNoticeFirst[NOTICE_UPDATES+1];	// first line of each update; [count] is the end
static int	sinNoticeCount = -1;				// updates; -1: the file was not read yet
static int	sinNoticePage = 0;					// the one shown, 0 the newest
static int	sinNoticeOpen = 0;
static sinNOTICE_ROW sinNoticeRow[NOTICE_ROWS];
static int	sinNoticeRowCount = 0;
static int	sinNoticeLaidOut = 0;				// screen width the rows below were laid out for
static RECT	sinNoticeWindow , sinNoticeButton , sinNoticeHelp , sinNoticeCross , sinNoticeCorner;
static RECT	sinNoticeOlder , sinNoticeNewer;

static void sinNoticeLoad()
{
	char	szLine[200] , szSeen[200];
	int		lines = 0 , inBlock = 0;
	FILE	*fp;

	sinNoticeCount = 0;
	if ( (fp = fopen( NOTICE_FILE , "rb" ))==0 ) return;
	while( lines<NOTICE_LINES && fgets( szLine , sizeof(szLine) , fp ) ) {
		szLine[ strcspn( szLine , "\r\n" ) ] = 0;
		if ( !szLine[0] ) { inBlock = 0; continue; }
		if ( !inBlock ) {
			if ( sinNoticeCount>=NOTICE_UPDATES ) break;
			sinNoticeFirst[sinNoticeCount++] = lines;
			inBlock = 1;
		}
		lstrcpy( sinNoticeText[lines++] , szLine );
	}
	sinNoticeFirst[sinNoticeCount] = lines;
	fclose( fp );
	if ( !sinNoticeCount ) return;

	ZeroMemory( szSeen , sizeof(szSeen) );
	fp = fopen( NOTICE_SEEN_FILE , "rb" );
	if ( fp ) {
		fread( szSeen , 1 , sizeof(szSeen)-1 , fp );
		fclose( fp );
	}
	sinNoticeOpen = lstrcmp( szSeen , sinNoticeText[0] )!=0;
}

static void sinNoticeClose()
{
	FILE *fp = fopen( NOTICE_SEEN_FILE , "wb" );
	if ( fp ) {
		fwrite( sinNoticeText[0] , 1 , lstrlen(sinNoticeText[0]) , fp );
		fclose( fp );
	}
	sinNoticeOpen = 0;
}

static void sinNoticeTurn( int step )
{
	int page = sinNoticePage+step;
	if ( page<0 || page>=sinNoticeCount ) return;
	sinNoticePage = page;
	sinNoticeLaidOut = 0;
}

static int sinNoticeWidth( HDC hdc , const char *text , int len )
{
	SIZE size = { 0 , 0 };
	GetTextExtentPoint32( hdc , text , len , &size );
	return size.cx;
}

// how much of text goes on a row maxW wide: whole words, or cut when one word is too long
int sinNoticeFit( HDC hdc , const char *text , int maxW )
{
	int len = lstrlen( text );
	int cut = len;

	while( cut>1 && sinNoticeWidth( hdc , text , cut )>maxW ) {
		int space = cut-1;
		while( space>0 && text[space]!=' ' ) space--;
		cut = space>0 ? space : cut-1;
	}
	return cut;
}

static void sinNoticeLayout( HDC hdc )
{
	int w , h , x , y , top , cnt , len , kind , page , rows , maxY;
	const char *text;

	w = WinSizeX-40;
	if ( w>600 ) w = 600;

	// every update is measured, so the window keeps one size while turning pages
	maxY = 0;
	sinNoticeRowCount = 0;
	for( page=0;page<sinNoticeCount;page++ ) {
		y = 0;
		rows = 0;
		for( cnt=sinNoticeFirst[page]+1;cnt<sinNoticeFirst[page+1];cnt++ ) {
			text = sinNoticeText[cnt];
			kind = ( text[0]=='-' && text[1]==' ' ) ? 1 : 0;
			if ( kind ) text += 2;
			else if ( rows ) y += 10;		// room above a heading
			while( *text && rows<NOTICE_ROWS ) {
				len = sinNoticeFit( hdc , text , kind ? w-72 : w-48 );
				if ( page==sinNoticePage ) {
					sinNoticeRow[rows].text = text;
					sinNoticeRow[rows].len = len;
					sinNoticeRow[rows].y = y;
					sinNoticeRow[rows].kind = kind;
					sinNoticeRowCount = rows+1;
				}
				rows++;
				y += NOTICE_ROW_H;
				text += len;
				while( *text==' ' ) text++;
				if ( kind ) kind = 2;
			}
		}
		if ( y>maxY ) maxY = y;
	}

	h = 96 + maxY + 72;				// title, page row, rows, the leather panel
	if ( h>WinSizeY-20 ) h = WinSizeY-20;
	x = (WinSizeX-w)/2;
	top = (WinSizeY-h)/2;
	SetRect( &sinNoticeWindow , x , top , x+w , top+h );
	SetRect( &sinNoticeCross , x+w-34 , top+11 , x+w-12 , top+33 );
	SetRect( &sinNoticeOlder , x+20 , top+56 , x+130 , top+56+NOTICE_BUTTON_H );
	SetRect( &sinNoticeNewer , x+w-130 , top+56 , x+w-20 , top+56+NOTICE_BUTTON_H );
	y = top+h-35;					// on the panel of the bottom pieces
	SetRect( &sinNoticeHelp , WinSizeX/2-170 , y , WinSizeX/2-10 , y+NOTICE_BUTTON_H );
	SetRect( &sinNoticeButton , WinSizeX/2+10 , y , WinSizeX/2+170 , y+NOTICE_BUTTON_H );
	sinNoticeLaidOut = WinSizeX;
}

static int sinNoticeInside( const RECT *lpRect )
{
	return pCursorPos.x>=lpRect->left && pCursorPos.x<lpRect->right &&
		pCursorPos.y>=lpRect->top && pCursorPos.y<lpRect->bottom;
}

static void sinNoticeFill( DWORD Color , int x , int y , int w , int h )
{
	dsDrawColorBoxFloat( Color , (float)x , (float)y , (float)w , (float)h );
}

// a box with a border around it
// the window: nine pieces stretched to size, as cSINSOD2::Draw puts them together
static void sinNoticeFrame( const RECT *lpRect )
{
	int x = lpRect->left , y = lpRect->top;
	int w = lpRect->right-x , h = lpRect->bottom-y;

	dsDrawTexImage( MatSod2Box[0] , x , y , 64 , 32 , 255 );
	dsDrawTexImage( MatSod2Box[1] , x+64 , y , w-128 , 32 , 255 );
	dsDrawTexImage( MatSod2Box[2] , x+w-64 , y , 64 , 32 , 255 );
	dsDrawTexImage( MatSod2Box[3] , x-1 , y+32 , 64 , h-96 , 255 );
	dsDrawTexImage( MatSod2Box[4] , x+63 , y+32 , w-127 , h-96 , 255 );
	dsDrawTexImage( MatSod2Box[5] , x+w-64 , y+32 , 64 , h-96 , 255 );
	dsDrawTexImage( MatSod2Box[6] , x , y+h-64 , 64 , 64 , 255 );
	dsDrawTexImage( MatSod2Box[7] , x+64 , y+h-64 , w-128 , 64 , 255 );
	dsDrawTexImage( MatSod2Box[8] , x+w-64 , y+h-64 , 64 , 64 , 255 );
}

// the leather button at any width: its two ends, and its middle repeated (no stretching).
// DrawSprite takes the source as left, top, right, bottom.
static void sinNoticeSkin( const RECT *lpRect )
{
	int x , len;

	DrawSprite( lpRect->left , lpRect->top , lpbltr_ButtonBox , 0 , 0 , 10 , NOTICE_BUTTON_H );
	for( x=lpRect->left+10;x<lpRect->right-10;x+=len ) {
		len = lpRect->right-10-x;
		if ( len>48 ) len = 48;
		DrawSprite( x , lpRect->top , lpbltr_ButtonBox , 10 , 0 , 10+len , NOTICE_BUTTON_H );
	}
	DrawSprite( lpRect->right-10 , lpRect->top , lpbltr_ButtonBox , 58 , 0 , 68 , NOTICE_BUTTON_H );
}

static void sinNoticeLabel( HDC hdc , const RECT *lpRect , const char *text , COLORREF Color )
{
	SetTextColor( hdc , Color );
	dsTextLineOut( hdc , ( lpRect->left+lpRect->right-sinNoticeWidth( hdc , text , lstrlen(text) ) )/2 ,
		( lpRect->top+lpRect->bottom )/2-7 , text , lstrlen(text) );
}

static void sinNoticeButtonLabel( HDC hdc , const RECT *lpRect , const char *text )
{
	sinNoticeLabel( hdc , lpRect , text , sinNoticeInside( lpRect ) ? NOTICE_TEXT_HOVER : NOTICE_TEXT_IDLE );
}

// ---- the Settings window, opened from the Help/Quit menu (sinInterFace.cpp) ----
// It only draws: the options, their values and where they are saved are web\settings.js's
// (Module.ptMenu), the same ones as the page's Settings panel.
#define	OPTION_ROWS		16
#define	OPTION_ROW_H	28

static char	sinOptionText[1024];
static char	*sinOptionName[OPTION_ROWS] , *sinOptionValue[OPTION_ROWS];
static int	sinOptionCount = 0;
static int	sinOptionOpen = 0;
static RECT	sinOptionWindow , sinOptionCross , sinOptionOk;
static RECT	sinOptionBack[OPTION_ROWS] , sinOptionNext[OPTION_ROWS];

static void sinOptionRead()
{
	char *p , *tab , *end;

	sinOptionText[0] = 0;
#ifdef PT_WEB
	EM_ASM({
		var t = Module['ptMenu'] ? Module['ptMenu'].rows() : '';
		var n = Math.min( t.length , $1-1 );
		for( var i=0;i<n;i++ ) HEAPU8[$0+i] = t.charCodeAt(i) & 127;
		HEAPU8[$0+n] = 0;
	} , sinOptionText , (int)sizeof(sinOptionText) );
#endif
	sinOptionCount = 0;
	for( p=sinOptionText;*p && sinOptionCount<OPTION_ROWS;p=end ) {
		end = p;
		while( *end && *end!='\n' ) end++;
		if ( *end ) *end++ = 0;
		tab = p;
		while( *tab && *tab!='\t' ) tab++;
		if ( *tab ) *tab++ = 0;
		sinOptionName[sinOptionCount] = p;
		sinOptionValue[sinOptionCount] = tab;
		sinOptionCount++;
	}
}

static void sinOptionLayout()
{
	int cnt , w , h , x , y;

	w = 480;
	h = 60 + sinOptionCount*OPTION_ROW_H + 56;
	x = (WinSizeX-w)/2;
	y = (WinSizeY-h)/2;
	SetRect( &sinOptionWindow , x , y , x+w , y+h );
	SetRect( &sinOptionCross , x+w-34 , y+11 , x+w-12 , y+33 );
	for( cnt=0;cnt<sinOptionCount;cnt++ ) {
		SetRect( &sinOptionBack[cnt] , x+w-220 , y+52+cnt*OPTION_ROW_H , x+w-192 , y+52+cnt*OPTION_ROW_H+NOTICE_BUTTON_H );
		SetRect( &sinOptionNext[cnt] , x+w-52 , y+52+cnt*OPTION_ROW_H , x+w-24 , y+52+cnt*OPTION_ROW_H+NOTICE_BUTTON_H );
	}
	SetRect( &sinOptionOk , WinSizeX/2-80 , y+h-35 , WinSizeX/2+80 , y+h-35+NOTICE_BUTTON_H );
}

void sinOption_Show()
{
	sinOptionRead();
	if ( !sinOptionCount ) return;
	sinOptionLayout();
	sinOptionOpen = 1;
}

static void sinOptionClick()
{
	int cnt , step;

	if ( sinNoticeInside( &sinOptionOk ) || sinNoticeInside( &sinOptionCross ) ) {
		sinOptionOpen = 0;
		return;
	}
	for( cnt=0;cnt<sinOptionCount;cnt++ ) {
		step = sinNoticeInside( &sinOptionBack[cnt] ) ? -1 : sinNoticeInside( &sinOptionNext[cnt] ) ? 1 : 0;
		if ( !step ) continue;
#ifdef PT_WEB
		EM_ASM({ if ( Module['ptMenu'] ) Module['ptMenu'].step( $0 , $1 ); } , cnt , step );
#endif
		sinOptionRead();
		return;
	}
}

void sinOptionDraw()
{
	HDC		hdc;
	int		cnt , left , OldArray;
	RECT	rc;

	if ( !sinOptionOpen ) return;
	sinOptionRead();			// values can change outside it (Esc leaves fullscreen)
	sinOptionLayout();			// the screen size can change from this very window
	left = sinOptionWindow.left;

	OldArray = dsDrawOffsetArray;
	dsDrawOffsetArray = dsARRAY_TOP;
	lpD3DDevice->BeginScene();
	sinNoticeFill( RGBA_MAKE( 10,9,8,200 ) , left+8 , sinOptionWindow.top+8 , sinOptionWindow.right-left-16 , sinOptionWindow.bottom-sinOptionWindow.top-46 );
	sinNoticeFrame( &sinOptionWindow );
	dsDrawTexImage( MatSod2Box[9] , left+7 , sinOptionWindow.top+37 , sinOptionWindow.right-left-14 , 16 , 255 );
	lpD3DDevice->EndScene();

	for( cnt=0;cnt<sinOptionCount;cnt++ ) {
		sinNoticeSkin( &sinOptionBack[cnt] );
		sinNoticeSkin( &sinOptionNext[cnt] );
	}
	sinNoticeSkin( &sinOptionOk );

	lpDDSBack->GetDC( &hdc );
	SelectObject( hdc , sinBoldFont );
	SetBkMode( hdc , TRANSPARENT );
	SetRect( &rc , left , sinOptionWindow.top+8 , sinOptionWindow.right , sinOptionWindow.top+38 );
	sinNoticeLabel( hdc , &rc , "Configura\347\365es" , RGB(255,220,140) );
	for( cnt=0;cnt<sinOptionCount;cnt++ ) {
		SetTextColor( hdc , RGB(228,228,232) );
		dsTextLineOut( hdc , left+28 , sinOptionBack[cnt].top+4 , sinOptionName[cnt] , lstrlen(sinOptionName[cnt]) );
		SetRect( &rc , sinOptionBack[cnt].right , sinOptionBack[cnt].top , sinOptionNext[cnt].left , sinOptionBack[cnt].bottom );
		sinNoticeLabel( hdc , &rc , sinOptionValue[cnt] , RGB(255,240,210) );
		sinNoticeButtonLabel( hdc , &sinOptionBack[cnt] , "<" );
		sinNoticeButtonLabel( hdc , &sinOptionNext[cnt] , ">" );
	}
	sinNoticeButtonLabel( hdc , &sinOptionOk , "FECHAR" );
	sinNoticeButtonLabel( hdc , &sinOptionCross , "X" );
	lpDDSBack->ReleaseDC( hdc );
	dsDrawOffsetArray = OldArray;
}

// ---- "Auto Caca (Beta)": the switch and the choices of AutoHunt.cpp, on three pages
#define	HUNT_NAME		"Auto Ca\347a (Beta)"
#define	HUNT_TABS		4
#define	HUNT_ROWS		16				// as many as the learned skills, at the most
#define	HUNT_ROW_H		25				// a skill's row is as high as fits, up to HUNT_ICON_H: it has the skill's picture
#define	HUNT_ICON_H		36
static int	sinHuntOpen = 0;
#ifdef PT_WEB
enum { HUNT_TAB_SKILL , HUNT_TAB_SAFE , HUNT_TAB_DROP , HUNT_TAB_GROUP };
static int	sinHuntTab = HUNT_TAB_SKILL , sinHuntCount = 0;
static int	sinHuntRow[HUNT_ROWS];		// the skill, potion or kind of item of each row
static RECT	sinHuntIcon[HUNT_ROWS];		// the skill's picture
static RECT	sinHuntCorner , sinHuntWindow , sinHuntCross , sinHuntGo , sinHuntOk;
static RECT	sinHuntPage[HUNT_TABS] , sinHuntBack[HUNT_ROWS] , sinHuntNext[HUNT_ROWS];

static void sinHuntLayout()
{
	int cnt , x , y , w = 480 , h , row = HUNT_ROW_H , top;

	sinHuntCount = 0;
	if ( sinHuntTab==HUNT_TAB_SKILL ) {			// the attacks, then the buffs
		for( int buff=0;buff<2;buff++ )
			for( cnt=1;cnt<SIN_MAX_USE_SKILL && sinHuntCount<HUNT_ROWS;cnt++ ) {
				int kind = AutoHunt_SkillKind( cnt );
				if ( kind!=HUNT_SKILL_NONE && ( kind==HUNT_SKILL_BUFF )==buff ) sinHuntRow[sinHuntCount++] = cnt;
			}
	}
	else {
		sinHuntCount = sinHuntTab==HUNT_TAB_SAFE ? HUNT_POTS : sinHuntTab==HUNT_TAB_GROUP ? HUNT_GROUP : HUNT_DROPS;
		for( cnt=0;cnt<sinHuntCount;cnt++ ) sinHuntRow[cnt] = cnt;
	}
	if ( sinHuntTab==HUNT_TAB_SKILL && sinHuntCount ) {
		row = (WinSizeY-8-116-68)/sinHuntCount;
		if ( row>HUNT_ICON_H ) row = HUNT_ICON_H;
		if ( row<HUNT_ROW_H ) row = HUNT_ROW_H;
	}
	h = sinHuntCount*row;
	if ( h<HUNT_DROPS*HUNT_ROW_H ) h = HUNT_DROPS*HUNT_ROW_H;
	h += 116+68;
	x = (WinSizeX-w)/2;
	y = (WinSizeY-h)/2;
	SetRect( &sinHuntWindow , x , y , x+w , y+h );
	SetRect( &sinHuntCross , x+w-34 , y+11 , x+w-12 , y+33 );
	for( cnt=0;cnt<HUNT_TABS;cnt++ )
		SetRect( &sinHuntPage[cnt] , x+24+cnt*109 , y+56 , x+24+cnt*109+105 , y+56+NOTICE_BUTTON_H );
	for( cnt=0;cnt<sinHuntCount;cnt++ ) {
		top = y+112+cnt*row+(row-HUNT_ROW_H)/2;
		SetRect( &sinHuntBack[cnt] , x+w-232 , top , x+w-204 , top+NOTICE_BUTTON_H );
		SetRect( &sinHuntNext[cnt] , x+w-52 , top , x+w-24 , top+NOTICE_BUTTON_H );
		SetRect( &sinHuntIcon[cnt] , x+24 , y+111+cnt*row , x+24+(row-2)*49/46 , y+111+cnt*row+row-2 );	// the picture is 49x46
	}
	SetRect( &sinHuntGo , WinSizeX/2-170 , y+h-35 , WinSizeX/2-10 , y+h-35+NOTICE_BUTTON_H );
	SetRect( &sinHuntOk , WinSizeX/2+10 , y+h-35 , WinSizeX/2+170 , y+h-35+NOTICE_BUTTON_H );
}

static void sinHuntClick()
{
	int cnt , step;

	if ( sinNoticeInside( &sinHuntOk ) || sinNoticeInside( &sinHuntCross ) ) sinHuntOpen = 0;
	if ( sinNoticeInside( &sinHuntGo ) ) AutoHunt_Set( !AutoHunt_Active() );
	for( cnt=0;cnt<sinHuntCount;cnt++ ) {
		step = sinNoticeInside( &sinHuntBack[cnt] ) ? -1 : sinNoticeInside( &sinHuntNext[cnt] ) ? 1 : 0;
		if ( !step ) continue;
		if ( sinHuntTab==HUNT_TAB_SKILL ) AutoHunt_SkillStep( sinHuntRow[cnt] , step );
		else if ( sinHuntTab==HUNT_TAB_SAFE ) AutoHunt_PotStep( sinHuntRow[cnt] , step );
		else if ( sinHuntTab==HUNT_TAB_GROUP ) AutoHunt_GroupFlip( sinHuntRow[cnt] );
		else AutoHunt_DropFlip( sinHuntRow[cnt] );
		return;
	}
	for( cnt=0;cnt<HUNT_TABS;cnt++ )
		if ( sinNoticeInside( &sinHuntPage[cnt] ) ) sinHuntTab = cnt;
}

// a row's name and value; returns the value's colour (dim when it is off)
static COLORREF sinHuntText( int row , char *name , char *value )
{
	static const char *pot[HUNT_POTS] = { "Po\347\343o de HP" , "Po\347\343o de RES" , "Po\347\343o de MANA" };
	static const char *drop[HUNT_DROPS] = { "Gold" , "Po\347\365es" , "Armas e armaduras" , "An\351is, amuletos e braceletes" ,
		"Sheltoms e Forces" , "Cristais" , "Outros itens" };
	int use , index = sinHuntRow[row];

	if ( sinHuntTab==HUNT_TAB_SKILL ) {
		use = AutoHunt_SkillUse( index );
		lstrcpy( name , sinSkill.UseSkill[index].Skill_Info.SkillName );	// as the skill window; sSkillName is the table's, in Korean
		if ( AutoHunt_SkillClash( index ) ) {
			lstrcpy( value , "conflita com outro" );
			return RGB(240,170,100);
		}
		if ( AutoHunt_SkillKind( index )==HUNT_SKILL_BUFF ) lstrcpy( value , use ? "manter buff ativo" : "buff desligado" );
		else if ( use>1 ) wsprintf( value , "%d monstros ou mais" , use );
		else lstrcpy( value , use ? "sempre" : "desligada" );
	}
	else if ( sinHuntTab==HUNT_TAB_SAFE ) {
		use = AutoHunt_Pot( index );
		lstrcpy( name , pot[index] );
		if ( use ) wsprintf( value , "abaixo de %d%%" , use );
		else lstrcpy( value , "desligada" );
	}
	else if ( sinHuntTab==HUNT_TAB_GROUP ) {
		use = AutoHunt_Group( index );
		lstrcpy( name , index ? "Seguir o l\355der do grupo" : "Aceitar pedido de grupo" );
		lstrcpy( value , !use ? "n\343o" : index ? "seguir e atacar junto" : "aceitar sozinho" );
	}
	else {
		use = AutoHunt_Drop( index );
		lstrcpy( name , drop[index] );
		lstrcpy( value , use ? "coletar" : "ignorar" );
	}
	return use ? RGB(255,240,210) : RGB(150,146,138);
}

static void sinHuntDraw()
{
	static const char *page[HUNT_TABS] = { "Habilidades" , "Seguran\347a" , "Drops" , "Grupo" };
	static const char *hint[HUNT_TABS] = { "A magia \351 usada com essa quantidade de monstros por perto." ,
		"As po\347\365es s\343o usadas enquanto a ca\347a est\341 ligada." , "Coleta o que cair por perto, entre um monstro e outro." ,
		"Vale com a ca\347a ligada, em qualquer mapa. O l\355der \351 quem convidou." };
	HDC		hdc;
	int		cnt , left , top , OldArray;
	RECT	rc;
	COLORREF Color;
	char	szName[64] , szValue[64];

	if ( !sinHuntOpen ) return;
	sinHuntLayout();
	left = sinHuntWindow.left;
	top = sinHuntWindow.top;

	OldArray = dsDrawOffsetArray;
	dsDrawOffsetArray = dsARRAY_TOP;
	lpD3DDevice->BeginScene();
	sinNoticeFill( RGBA_MAKE( 10,9,8,200 ) , left+8 , top+8 , sinHuntWindow.right-left-16 , sinHuntWindow.bottom-top-16 );
	sinNoticeFrame( &sinHuntWindow );
	dsDrawTexImage( MatSod2Box[9] , left+7 , top+37 , sinHuntWindow.right-left-14 , 16 , 255 );
	lpD3DDevice->EndScene();
	for( cnt=0;cnt<HUNT_TABS;cnt++ ) sinNoticeSkin( &sinHuntPage[cnt] );
	for( cnt=0;cnt<sinHuntCount;cnt++ ) {
		sinNoticeSkin( &sinHuntBack[cnt] );
		sinNoticeSkin( &sinHuntNext[cnt] );
		if ( sinHuntTab==HUNT_TAB_SKILL ) PtGfx_DrawImageRect( cSkill.lpSkillButton[sinHuntRow[cnt]] , &sinHuntIcon[cnt] );
	}
	sinNoticeSkin( &sinHuntGo );
	sinNoticeSkin( &sinHuntOk );

	lpDDSBack->GetDC( &hdc );
	SelectObject( hdc , sinBoldFont );
	SetBkMode( hdc , TRANSPARENT );
	SetRect( &rc , left , top+8 , sinHuntWindow.right , top+38 );
	sinNoticeLabel( hdc , &rc , HUNT_NAME , RGB(255,220,140) );
	for( cnt=0;cnt<HUNT_TABS;cnt++ ) {
		if ( cnt==sinHuntTab ) sinNoticeLabel( hdc , &sinHuntPage[cnt] , page[cnt] , RGB(255,220,140) );
		else sinNoticeButtonLabel( hdc , &sinHuntPage[cnt] , page[cnt] );
	}
	SetRect( &rc , left , top+84 , sinHuntWindow.right , top+106 );
	sinNoticeLabel( hdc , &rc , AutoHunt_Status() , AutoHunt_Active() ? RGB(150,230,130) : RGB(200,196,188) );
	for( cnt=0;cnt<sinHuntCount;cnt++ ) {
		Color = sinHuntText( cnt , szName , szValue );
		SetTextColor( hdc , RGB(228,228,232) );
		dsTextLineOut( hdc , sinHuntTab==HUNT_TAB_SKILL ? sinHuntIcon[cnt].right+8 : left+28 , sinHuntBack[cnt].top+4 , szName , lstrlen(szName) );
		SetRect( &rc , sinHuntBack[cnt].right , sinHuntBack[cnt].top , sinHuntNext[cnt].left , sinHuntBack[cnt].bottom );
		sinNoticeLabel( hdc , &rc , szValue , Color );
		sinNoticeButtonLabel( hdc , &sinHuntBack[cnt] , "<" );
		sinNoticeButtonLabel( hdc , &sinHuntNext[cnt] , ">" );
	}
	if ( !sinHuntCount ) {
		SetRect( &rc , left , top+112 , sinHuntWindow.right , top+212 );
		sinNoticeLabel( hdc , &rc , "Nenhuma habilidade de ataque ou buff aprendida." , RGB(200,196,188) );
	}
	SetRect( &rc , left , sinHuntWindow.bottom-64 , sinHuntWindow.right , sinHuntWindow.bottom-42 );
	sinNoticeLabel( hdc , &rc , hint[sinHuntTab] , RGB(170,166,158) );
	sinNoticeButtonLabel( hdc , &sinHuntGo , AutoHunt_Active() ? "PAUSAR" : "INICIAR" );
	sinNoticeButtonLabel( hdc , &sinHuntOk , "FECHAR" );
	sinNoticeButtonLabel( hdc , &sinHuntCross , "X" );
	lpDDSBack->ReleaseDC( hdc );
	dsDrawOffsetArray = OldArray;
}
#endif

// ---- the Premium Shop: items sold for the character's gold. The server owns the list, the
// prices (premium.txt beside server.ini) and the sale (SrcServer\OnSever.cpp rsRecvPtShop).
#define	SHOP_NAME		"Premium Shop"
#define	SHOP_COLS		6				// at most; as many as the screen has room for
#define	SHOP_ROWS		3
#define	SHOP_CARDS		(SHOP_COLS*SHOP_ROWS)
#define	SHOP_CARD_W		148
#define	SHOP_CARD_H		176
#define	SHOP_ICON_H		96				// a costume's picture is 66x88
#define	SHOP_GAP		8
#define	SHOP_SIDE		148				// the category column
#define	SHOP_ROW_H		30
#define	SHOP_TIMES		6
#define	SHOP_INFO_FILE	"shop-info.txt"	// "CODE text", '|' breaks a line; web\pre.js fetches it as updates.txt
#define	SHOP_INFO_W		270
#define	SHOP_INFO_ROWS	16

static TRANS_PT_SHOP	sinShopList;		// categories and the server's answer
static PT_SHOP_ITEM	sinShopItem[PT_SHOP_MAX];
static int	sinShopTotal = 0;
static int	sinShopOpen = 0 , sinShopHave = 0 , sinShopBusy = 0;
static int	sinShopConfirm = -1;			// the item waiting for a second click
static int	sinShopCat = 0;					// 0: every item, else category+1
static int	sinShopPage = 0 , sinShopPages = 1;
static int	sinShopTyping = 0;				// the search box has the keyboard
static char	sinShopFind[24];				// searched in every category
static int	sinShopCount = 0 , sinShopShown[SHOP_CARDS];	// the items on this page
static char	sinShopMsg[96];
static DWORD	sinShopPostTime = 0;		// asked the Item Distributor at this time, 0: not waiting
static RECT	sinShopWindow , sinShopCross , sinShopOk , sinShopPost , sinShopCorner , sinShopBox , sinShopPrev , sinShopNext;
static const struct { int hours; const char *name; } sinShopTime[SHOP_TIMES] = {
	{ 0 , "Todos" } , { 1 , "1 hora" } , { 3 , "3 horas" } , { 24 , "1 dia" } , { 7*24 , "7 dias" } , { 30*24 , "30 dias" } };
static int	sinShopTimeSel = 0;				// the duration filter
static RECT	sinShopTimeRect[SHOP_TIMES];
static struct { DWORD Code; char szText[200]; } sinShopInfo[PT_SHOP_MAX];	// what each item does
static int	sinShopInfoCount = -1;			// -1: the file was not read yet
static RECT	sinShopCatRect[PT_SHOP_GROUPS+1] , sinShopCard[SHOP_CARDS] , sinShopBuy[SHOP_CARDS];

// the item's inventory picture, as a material so it can be drawn twice its 22x22 size
struct SHOP_ICON { DWORD Code; LPDIRECTDRAWSURFACE4 lpDDS; int w , h; };

// the icon as the inventory draws it: the bitmap itself, one pixel per pixel (many are only 22x22)
static SHOP_ICON *sinShopIcon( DWORD Code )
{
	extern int g_DibLastReadWidth , g_DibLastReadHeight;
	static SHOP_ICON	icon[PT_SHOP_MAX];
	static int			count = 0;
	char	szPath[128];
	int		cnt;

	for( cnt=0;cnt<count;cnt++ )
		if ( icon[cnt].Code==Code ) return &icon[cnt];
	if ( count>=PT_SHOP_MAX ) return 0;
	for( cnt=0;cnt<MAX_ITEM;cnt++ ) {
		if ( sItem[cnt].CODE!=Code ) continue;
		wsprintf( szPath , "Image\\sinImage\\Items\\%s\\it%s.bmp" , sItem[cnt].ItemFilePath , sItem[cnt].LastCategory );
		icon[count].Code = Code;
		icon[count].lpDDS = LoadDibSurfaceOffscreen( szPath );
		icon[count].w = g_DibLastReadWidth;
		icon[count].h = g_DibLastReadHeight;
		return &icon[count++];
	}
	return 0;
}

static void sinShopSend( int What , int Item )
{
	static TRANS_PT_SHOP req;

	ZeroMemory( &req , sizeof(req) );
	req.code = smTRANSCODE_PT_SHOP;
	req.size = (int)( (char *)&req.Item[1] - (char *)&req );	// the server reads no more than one item
	req.WParam = What;
	if ( What==PT_SHOP_BUY ) memcpy( &req.Item[0] , &sinShopItem[Item] , sizeof(req.Item[0]) );
	if ( smWsockServer ) smWsockServer->Send( (char *)&req , req.size , TRUE );
}

static void sinShopInfoLoad()
{
	char	szLine[240] , szCode[16];
	int		cnt , n;
	FILE	*fp;

	sinShopInfoCount = 0;
	if ( (fp = fopen( SHOP_INFO_FILE , "rb" ))==0 ) return;
	while( sinShopInfoCount<PT_SHOP_MAX && fgets( szLine , sizeof(szLine) , fp ) ) {
		szLine[ strcspn( szLine , "\r\n" ) ] = 0;
		n = 0;
		if ( sscanf( szLine , "%15s %n" , szCode , &n )<1 || !n || !szLine[n] ) continue;
		for( cnt=0;cnt<MAX_ITEM;cnt++ )
			if ( sItem[cnt].CODE && !lstrcmpi( szCode , sItem[cnt].LastCategory ) ) break;
		if ( cnt>=MAX_ITEM ) continue;
		sinShopInfo[sinShopInfoCount].Code = sItem[cnt].CODE;
		lstrcpyn( sinShopInfo[sinShopInfoCount++].szText , szLine+n , sizeof(sinShopInfo[0].szText) );
	}
	fclose( fp );
}

static void sinShopShow()
{
	if ( sinShopInfoCount<0 ) sinShopInfoLoad();
	sinShopOpen = 1;
	sinShopHave = sinShopBusy = sinShopTyping = 0;
	sinShopTotal = 0;
	sinShopCat = sinShopPage = sinShopTimeSel = 0;
	sinShopFind[0] = 0;
	sinShopConfirm = -1;
	sinShopMsg[0] = 0;
	sinShopPostTime = 0;
	sinShopSend( PT_SHOP_LIST , 0 );
}

// The Item Distributor from anywhere: the same request the server sends itself when that NPC is
// clicked. Its answer opens the NPC's own box, one item after the other.
static void sinShopPostAsk()
{
	if ( cTrade.OpenFlag || cWareHouse.OpenFlag || cCraftItem.OpenFlag || cShop.OpenFlag || cMixtureReset.OpenFlag ||
		cMyShop.OpenFlag || cCharShop.OpenFlag || MyShopSendButton || SmeltingItem.OpenFlag || ManufactureItem.m_OpenFlag ) {
		lstrcpy( sinShopMsg , "Feche a troca, loja ou armaz\351m antes de retirar." );
		return;
	}
	if ( sinShopPostTime ) return;
	SendItemExpress( 0 , 0 , TRUE );
	sinShopPostTime = GetTickCount()|1;
	lstrcpy( sinShopMsg , "Consultando o Distribuidor..." );
}

// netplay.cpp: the distributor answered. Its box is under this window: out of its way
void sinShop_PostAnswer( int Show )
{
	if ( Show ) sinShopOpen = 0;		// a late answer too
	if ( !sinShopPostTime ) return;
	sinShopPostTime = 0;
	if ( Show ) return;
	lstrcpy( sinShopMsg , "Nenhum item para retirar." );
}

// netplay.cpp: the list, or the answer to a purchase
void sinShop_Recv( TRANS_PT_SHOP *lpShop )
{
	int cnt , n = lpShop->Count;

	if ( n<0 || n>PT_SHOP_ITEMS ) n = 0;
	if ( lpShop->First==0 ) sinShopTotal = 0;		// a new list, it may come in several packets
	else if ( lpShop->First!=sinShopTotal ) return;
	if ( n>PT_SHOP_MAX-sinShopTotal ) n = PT_SHOP_MAX-sinShopTotal;
	memcpy( &sinShopItem[sinShopTotal] , lpShop->Item , n*sizeof(PT_SHOP_ITEM) );
	for( cnt=sinShopTotal;cnt<sinShopTotal+n;cnt++ )
		sinShopItem[cnt].szName[sizeof(sinShopItem[cnt].szName)-1] = 0;
	sinShopTotal += n;
	if ( lpShop->First ) return;

	memcpy( &sinShopList , lpShop , sizeof(sinShopList) );
	if ( sinShopList.Groups<0 || sinShopList.Groups>PT_SHOP_GROUPS ) sinShopList.Groups = 0;
	for( cnt=0;cnt<sinShopList.Groups;cnt++ )
		sinShopList.szGroup[cnt][sizeof(sinShopList.szGroup[cnt])-1] = 0;
	if ( sinShopCat>sinShopList.Groups ) sinShopCat = 0;
	sinShopHave = 1;
	sinShopBusy = 0;
	sinShopConfirm = -1;

	if ( sinShopList.WParam==PT_SHOP_BOUGHT && sinShopList.Paid>0 ) {
		sinMinusMoney( sinShopList.Paid );	// the server has taken it already
		SaveGameData();
		lstrcpy( sinShopMsg , "Comprado! Clique em DISTRIBUIDOR para retirar." );
	}
	if ( sinShopList.WParam==PT_SHOP_NOGOLD ) lstrcpy( sinShopMsg , "Ouro insuficiente." );
	if ( sinShopList.WParam==PT_SHOP_GONE ) lstrcpy( sinShopMsg , "A lista mudou. Confira os pre\347os." );
	if ( sinShopList.WParam==PT_SHOP_FAIL ) lstrcpy( sinShopMsg , "N\343o foi poss\355vel entregar. Ouro n\343o cobrado." );
}

static void sinShopNumber( char *out , int value )
{
	// gold as players write it: 500k , 1kk , 1.5kk , 2kkk (cut at 2 decimals, never rounded up)
	int unit = value>=1000000000 ? 1000000000 : value>=1000000 ? 1000000 : value>=1000 ? 1000 : 1;
	int cents = unit>1 ? (value%unit)/(unit/100) : 0;
	const char *suffix = unit==1000000000 ? "kkk" : unit==1000000 ? "kk" : unit==1000 ? "k" : "";

	if ( !cents ) wsprintf( out , "%d%s" , value/unit , suffix );
	else if ( cents%10==0 ) wsprintf( out , "%d.%d%s" , value/unit , cents/10 , suffix );
	else wsprintf( out , "%d.%02d%s" , value/unit , cents , suffix );
}

static int sinShopHas( const char *text , const char *find )	// ignores case
{
	int len = lstrlen( find );

	for( ;*text;text++ )
		if ( !_strnicmp( text , find , len ) ) return TRUE;
	return FALSE;
}

// how long the item lasts, from the "(... 7 dias)" at the end of its name; 0: no time in it
static int sinShopHours( int item )
{
	const char *text = strrchr( sinShopItem[item].szName , '(' );
	int n;

	for( ;text && *text;text++ ) {
		if ( *text<'0' || *text>'9' ) continue;
		n = atoi( text );
		while( *text>='0' && *text<='9' ) text++;
		if ( !_strnicmp( text , " hora" , 5 ) ) return n;
		if ( !_strnicmp( text , " dia" , 4 ) ) return n*24;
		if ( !*text ) break;
	}
	return 0;
}

static int sinShopInTime( int item )
{
	return !sinShopTimeSel || sinShopHours( item )==sinShopTime[sinShopTimeSel].hours;
}

static int sinShopMatches( int item )
{
	int group = sinShopItem[item].Group;

	if ( !sinShopInTime( item ) ) return FALSE;
	if ( !sinShopFind[0] ) return !sinShopCat || group==sinShopCat-1;
	return sinShopHas( sinShopItem[item].szName , sinShopFind ) ||
		( group>=0 && group<sinShopList.Groups && sinShopHas( sinShopList.szGroup[group] , sinShopFind ) );
}

static void sinShopLayout()
{
	int cnt , found = 0 , w , h , x , y , left , mid , cols , rows , cards , chip;

	cols = ( WinSizeX-20-(18+SHOP_SIDE+10+18)+SHOP_GAP )/( SHOP_CARD_W+SHOP_GAP );
	if ( cols>SHOP_COLS ) cols = SHOP_COLS;
	if ( cols<1 ) cols = 1;
	rows = ( WinSizeY-10-158 )/( SHOP_CARD_H+SHOP_GAP );
	if ( rows>SHOP_ROWS ) rows = SHOP_ROWS;
	if ( rows<2 ) rows = 2;				// the category column needs them
	cards = cols*rows;

	for( cnt=0;sinShopHave && cnt<sinShopTotal;cnt++ ) if ( sinShopMatches( cnt ) ) found++;
	sinShopPages = found ? (found+cards-1)/cards : 1;
	if ( sinShopPage>=sinShopPages ) sinShopPage = sinShopPages-1;		// the screen grew
	sinShopCount = found = 0;
	for( cnt=0;sinShopHave && cnt<sinShopTotal;cnt++ ) {
		if ( !sinShopMatches( cnt ) ) continue;
		if ( found/cards==sinShopPage ) sinShopShown[sinShopCount++] = cnt;
		found++;
	}

	w = 18 + SHOP_SIDE + 10 + cols*SHOP_CARD_W + (cols-1)*SHOP_GAP + 18;
	h = 158 + rows*( SHOP_CARD_H+SHOP_GAP );
	x = (WinSizeX-w)/2;
	y = (WinSizeY-h)/2;
	left = x+18+SHOP_SIDE+10;				// of the cards
	mid = (left+x+w-18)/2;
	SetRect( &sinShopWindow , x , y , x+w , y+h );
	SetRect( &sinShopCross , x+w-34 , y+11 , x+w-12 , y+33 );
	chip = x+w-18-left<600 ? 52 : 68;		// the duration filter: the corner right of the search
	for( cnt=0;cnt<SHOP_TIMES;cnt++ )
		SetRect( &sinShopTimeRect[cnt] , x+w-18-(SHOP_TIMES-cnt)*chip+2 , y+48 , x+w-18-(SHOP_TIMES-1-cnt)*chip , y+70 );
	SetRect( &sinShopBox , left , y+48 , sinShopTimeRect[0].left-8 , y+70 );
	for( cnt=0;cnt<=PT_SHOP_GROUPS;cnt++ )
		SetRect( &sinShopCatRect[cnt] , x+18 , y+78+cnt*SHOP_ROW_H , x+18+SHOP_SIDE , y+78+cnt*SHOP_ROW_H+NOTICE_BUTTON_H );
	for( cnt=0;cnt<cards;cnt++ ) {
		int cx = left+(cnt%cols)*(SHOP_CARD_W+SHOP_GAP);
		int cy = y+78+(cnt/cols)*(SHOP_CARD_H+SHOP_GAP);
		SetRect( &sinShopCard[cnt] , cx , cy , cx+SHOP_CARD_W , cy+SHOP_CARD_H );
		SetRect( &sinShopBuy[cnt] , cx+18 , cy+SHOP_CARD_H-NOTICE_BUTTON_H-3 , cx+SHOP_CARD_W-18 , cy+SHOP_CARD_H-3 );
	}
	SetRect( &sinShopPrev , mid-100 , y+h-84 , mid-66 , y+h-84+NOTICE_BUTTON_H );
	SetRect( &sinShopNext , mid+66 , y+h-84 , mid+100 , y+h-84+NOTICE_BUTTON_H );
	SetRect( &sinShopPost , x+18 , y+h-84 , x+18+SHOP_SIDE , y+h-84+NOTICE_BUTTON_H );
	SetRect( &sinShopOk , WinSizeX/2-80 , y+h-35 , WinSizeX/2+80 , y+h-35+NOTICE_BUTTON_H );
}

static void sinShopTurn( int step )
{
	int page = sinShopPage+step;

	if ( page<0 || page>=sinShopPages ) return;
	sinShopPage = page;
	sinShopConfirm = -1;
	sinShopMsg[0] = 0;
}

static void sinShopSearch()		// the search text changed
{
	sinShopPage = 0;
	sinShopConfirm = -1;
	sinShopMsg[0] = 0;
}

static void sinShopClick()
{
	int cnt , item;

	sinShopLayout();
	if ( sinNoticeInside( &sinShopOk ) || sinNoticeInside( &sinShopCross ) ) {
		sinShopOpen = 0;
		return;
	}
	if ( sinShopBusy ) return;
	if ( sinNoticeInside( &sinShopPost ) ) { sinShopPostAsk(); return; }
	if ( !sinShopHave ) return;
	sinShopTyping = sinNoticeInside( &sinShopBox );
	for( cnt=0;cnt<=sinShopList.Groups;cnt++ ) {
		if ( !sinNoticeInside( &sinShopCatRect[cnt] ) ) continue;
		sinShopCat = cnt;
		sinShopFind[0] = 0;
		sinShopSearch();
		return;
	}
	for( cnt=0;cnt<SHOP_TIMES;cnt++ ) {
		if ( !sinNoticeInside( &sinShopTimeRect[cnt] ) ) continue;
		sinShopTimeSel = cnt;
		sinShopSearch();
		return;
	}
	if ( sinNoticeInside( &sinShopPrev ) ) { sinShopTurn( -1 ); return; }
	if ( sinNoticeInside( &sinShopNext ) ) { sinShopTurn( 1 ); return; }
	for( cnt=0;cnt<sinShopCount;cnt++ ) {
		if ( !sinNoticeInside( &sinShopBuy[cnt] ) ) continue;
		item = sinShopShown[cnt];
		if ( sinChar->Money<sinShopItem[item].Price ) {
			lstrcpy( sinShopMsg , "Ouro insuficiente." );
			sinShopConfirm = -1;
		}
		else if ( sinShopConfirm!=item ) {		// spending gold takes a second click
			sinShopConfirm = item;
			lstrcpy( sinShopMsg , "Clique em CONFIRMAR para comprar." );
		}
		else {
			sinShopBusy = 1;
			sinShopConfirm = -1;
			lstrcpy( sinShopMsg , "Comprando..." );
			sinShopSend( PT_SHOP_BUY , item );
		}
		return;
	}
	sinShopConfirm = -1;
}

static void sinShopCardText( HDC hdc , const RECT *lpCard , int y , const char *text , int len , COLORREF Color )
{
	SetTextColor( hdc , Color );
	dsTextLineOut( hdc , ( lpCard->left+lpCard->right-sinNoticeWidth( hdc , text , len ) )/2 , lpCard->top+y , text , len );
}

// what the item under the pointer does, beside its card and over everything else
static void sinShopDrawInfo()
{
	struct { const char *text; int len; } row[SHOP_INFO_ROWS];
	HDC		hdc;
	RECT	box;
	const char *text;
	char	*szName , szLine[64] , szGold[24];
	int		cnt , card , item , rows = 0 , len , end , h;

	for( card=0;card<sinShopCount;card++ ) if ( sinNoticeInside( &sinShopCard[card] ) ) break;
	if ( card>=sinShopCount ) return;
	item = sinShopShown[card];
	for( cnt=0;cnt<sinShopInfoCount;cnt++ ) if ( sinShopInfo[cnt].Code==sinShopItem[item].dwCode ) break;
	if ( cnt>=sinShopInfoCount ) return;
	szName = sinShopItem[item].szName;
	text = sinShopInfo[cnt].szText;

	lpDDSBack->GetDC( &hdc );
	SelectObject( hdc , sinBoldFont );
	while( *text && rows<SHOP_INFO_ROWS ) {
		len = sinNoticeFit( hdc , text , SHOP_INFO_W-24 );
		end = (int)strcspn( text , "|" );
		if ( end<len ) len = end;
		row[rows].text = text;
		row[rows++].len = len;
		text += len;
		if ( *text=='|' ) text++;
		while( *text==' ' ) text++;
	}
	lpDDSBack->ReleaseDC( hdc );

	h = 10+18+6+rows*16+6+16+10;
	box.left = sinShopCard[card].right+4;
	if ( box.left+SHOP_INFO_W>WinSizeX-4 ) box.left = sinShopCard[card].left-4-SHOP_INFO_W;
	if ( box.left<4 ) box.left = 4;
	box.top = sinShopCard[card].top;
	if ( box.top+h>WinSizeY-4 ) box.top = WinSizeY-4-h;
	box.right = box.left+SHOP_INFO_W;
	box.bottom = box.top+h;

	lpD3DDevice->BeginScene();
	sinNoticeFill( RGBA_MAKE( 170,130,60,255 ) , box.left , box.top , SHOP_INFO_W , h );
	sinNoticeFill( RGBA_MAKE( 14,12,10,255 ) , box.left+1 , box.top+1 , SHOP_INFO_W-2 , h-2 );
	lpD3DDevice->EndScene();

	lpDDSBack->GetDC( &hdc );
	SelectObject( hdc , sinBoldFont );
	SetBkMode( hdc , TRANSPARENT );
	SetTextColor( hdc , RGB(255,220,140) );
	dsTextLineOut( hdc , box.left+12 , box.top+10 , szName , lstrlen(szName) );
	SetTextColor( hdc , RGB(228,228,232) );
	for( cnt=0;cnt<rows;cnt++ ) dsTextLineOut( hdc , box.left+12 , box.top+34+cnt*16 , row[cnt].text , row[cnt].len );
	sinShopNumber( szGold , sinShopItem[item].Price );
	wsprintf( szLine , "%s ouro" , szGold );
	SetTextColor( hdc , RGB(255,205,60) );
	dsTextLineOut( hdc , box.left+12 , box.top+34+rows*16+6 , szLine , lstrlen(szLine) );
	lpDDSBack->ReleaseDC( hdc );
}

static void sinShopDraw()
{
	HDC		hdc;
	int		cnt , item , left , top , OldArray , len , cut;
	SHOP_ICON *icon[SHOP_CARDS];
	RECT	rc;
	char	szGold[24] , szLine[64] , *szName;

	if ( !sinShopOpen ) return;
	if ( sinShopPostTime && GetTickCount()-sinShopPostTime>4000 ) sinShop_PostAnswer( FALSE );	// an account without a box gets no answer
	sinShopLayout();
	left = sinShopWindow.left;
	top = sinShopWindow.top;
	for( cnt=0;cnt<sinShopCount;cnt++ ) icon[cnt] = sinShopIcon( sinShopItem[sinShopShown[cnt]].dwCode );	// before BeginScene

	OldArray = dsDrawOffsetArray;
	dsDrawOffsetArray = dsARRAY_TOP;
	lpD3DDevice->BeginScene();
	sinNoticeFill( RGBA_MAKE( 10,9,8,225 ) , left+8 , top+8 , sinShopWindow.right-left-16 , sinShopWindow.bottom-top-46 );
	sinNoticeFrame( &sinShopWindow );
	dsDrawTexImage( MatSod2Box[9] , left+7 , top+37 , sinShopWindow.right-left-14 , 16 , 255 );
	sinNoticeFill( sinShopTyping ? RGBA_MAKE( 200,160,90,255 ) : RGBA_MAKE( 92,70,42,255 ) , sinShopBox.left , sinShopBox.top , sinShopBox.right-sinShopBox.left , sinShopBox.bottom-sinShopBox.top );
	sinNoticeFill( RGBA_MAKE( 0,0,0,255 ) , sinShopBox.left+1 , sinShopBox.top+1 , sinShopBox.right-sinShopBox.left-2 , sinShopBox.bottom-sinShopBox.top-2 );
	for( cnt=0;cnt<sinShopCount;cnt++ ) {
		RECT *card = &sinShopCard[cnt];
		sinNoticeFill( RGBA_MAKE( 92,70,42,255 ) , card->left , card->top , SHOP_CARD_W , SHOP_CARD_H );
		sinNoticeFill( RGBA_MAKE( 24,20,16,255 ) , card->left+1 , card->top+1 , SHOP_CARD_W-2 , SHOP_CARD_H-2 );
	}
	// balance, then the categories: the chosen one is a lit row
	sinNoticeFill( RGBA_MAKE( 150,115,55,255 ) , left+18 , sinShopBox.top , SHOP_SIDE , 22 );
	sinNoticeFill( RGBA_MAKE( 24,20,16,255 ) , left+19 , sinShopBox.top+1 , SHOP_SIDE-2 , 20 );
	for( cnt=0;sinShopHave && cnt<=sinShopList.Groups;cnt++ ) {
		RECT *row = &sinShopCatRect[cnt];
		if ( cnt!=( sinShopFind[0] ? 0 : sinShopCat ) ) continue;
		sinNoticeFill( RGBA_MAKE( 170,130,60,255 ) , row->left , row->top , SHOP_SIDE , NOTICE_BUTTON_H );
		sinNoticeFill( RGBA_MAKE( 52,40,22,255 ) , row->left+1 , row->top+1 , SHOP_SIDE-2 , NOTICE_BUTTON_H-2 );
	}
	for( cnt=0;cnt<SHOP_TIMES;cnt++ ) {
		RECT *chip = &sinShopTimeRect[cnt];
		sinNoticeFill( cnt==sinShopTimeSel ? RGBA_MAKE( 170,130,60,255 ) : RGBA_MAKE( 92,70,42,255 ) , chip->left , chip->top , chip->right-chip->left , 22 );
		sinNoticeFill( cnt==sinShopTimeSel ? RGBA_MAKE( 52,40,22,255 ) : RGBA_MAKE( 24,20,16,255 ) , chip->left+1 , chip->top+1 , chip->right-chip->left-2 , 20 );
	}
	lpD3DDevice->EndScene();
	for( cnt=0;cnt<sinShopCount;cnt++ ) sinNoticeSkin( &sinShopBuy[cnt] );
	if ( sinShopPages>1 ) { sinNoticeSkin( &sinShopPrev ); sinNoticeSkin( &sinShopNext ); }
	sinNoticeSkin( &sinShopPost );
	sinNoticeSkin( &sinShopOk );
	for( cnt=0;cnt<sinShopCount;cnt++ ) {
		if ( !icon[cnt] || !icon[cnt]->lpDDS ) continue;
		DrawSprite( sinShopCard[cnt].left+(SHOP_CARD_W-icon[cnt]->w)/2 , sinShopCard[cnt].top+3+(SHOP_ICON_H-icon[cnt]->h)/2 ,
			icon[cnt]->lpDDS , 0 , 0 , icon[cnt]->w , icon[cnt]->h );
	}

	lpDDSBack->GetDC( &hdc );
	SelectObject( hdc , sinBoldFont );
	SetBkMode( hdc , TRANSPARENT );
	SetRect( &rc , left , top+8 , sinShopWindow.right , top+38 );
	sinNoticeLabel( hdc , &rc , SHOP_NAME , RGB(255,220,140) );
	sinShopNumber( szGold , sinChar->Money );
	wsprintf( szLine , "%s ouro" , szGold );
	SetRect( &rc , left+18 , sinShopBox.top , left+18+SHOP_SIDE , sinShopBox.bottom );
	sinNoticeLabel( hdc , &rc , szLine , RGB(255,205,60) );
	if ( sinShopTyping || sinShopFind[0] ) {
		wsprintf( szLine , "%s%s" , sinShopFind , sinShopTyping && (GetTickCount()/500&1) ? "_" : "" );
		SetTextColor( hdc , RGB(228,228,232) );
	}
	else {
		lstrcpy( szLine , "Pesquisar item..." );
		SetTextColor( hdc , RGB(140,135,125) );
	}
	dsTextLineOut( hdc , sinShopBox.left+8 , sinShopBox.top+4 , szLine , lstrlen(szLine) );
	for( cnt=0;sinShopHave && cnt<=sinShopList.Groups;cnt++ ) {
		RECT *row = &sinShopCatRect[cnt];
		int total = 0;
		for( item=0;item<sinShopTotal;item++ )
			if ( sinShopInTime( item ) && ( !cnt || sinShopItem[item].Group==cnt-1 ) ) total++;
		szName = cnt ? sinShopList.szGroup[cnt-1] : (char *)"Todos";
		SetTextColor( hdc , cnt==( sinShopFind[0] ? 0 : sinShopCat ) ? RGB(255,220,140) : sinNoticeInside( row ) ? NOTICE_TEXT_HOVER : NOTICE_TEXT_IDLE );
		dsTextLineOut( hdc , row->left+8 , row->top+4 , szName , lstrlen(szName) );
		wsprintf( szLine , "%d" , total );
		SetTextColor( hdc , RGB(150,145,135) );
		dsTextLineOut( hdc , row->right-8-sinNoticeWidth( hdc , szLine , lstrlen(szLine) ) , row->top+4 , szLine , lstrlen(szLine) );
	}
	for( cnt=0;cnt<SHOP_TIMES;cnt++ )
		sinNoticeLabel( hdc , &sinShopTimeRect[cnt] , sinShopTime[cnt].name ,
			cnt==sinShopTimeSel ? RGB(255,220,140) : sinNoticeInside( &sinShopTimeRect[cnt] ) ? NOTICE_TEXT_HOVER : NOTICE_TEXT_IDLE );
	if ( !sinShopCount ) {
		SetRect( &rc , sinShopBox.left , sinShopCard[0].top , sinShopWindow.right-18 , sinShopCard[0].bottom );
		sinNoticeLabel( hdc , &rc , !sinShopHave ? "Carregando..." : sinShopFind[0] || sinShopTimeSel ? "Nenhum item encontrado." : "Nada a venda no momento." , RGB(228,228,232) );
	}
	for( cnt=0;cnt<sinShopCount;cnt++ ) {
		RECT *card = &sinShopCard[cnt];
		item = sinShopShown[cnt];
		szName = sinShopItem[item].szName;
		len = lstrlen( szName );
		for( cut=len-1;cut>0 && szName[cut]!='(';cut-- );
		lstrcpyn( szLine , szName , cut>0 ? cut : len+1 );		// without the "(time)" at the end
		{
			int fit = sinNoticeFit( hdc , szLine , SHOP_CARD_W-8 );
			const char *rest = szLine+fit;
			while( *rest==' ' ) rest++;
			sinShopCardText( hdc , card , SHOP_ICON_H+1 , szLine , fit , RGB(235,235,240) );
			if ( *rest ) sinShopCardText( hdc , card , SHOP_ICON_H+13 , rest , sinNoticeFit( hdc , rest , SHOP_CARD_W-8 ) , RGB(235,235,240) );
		}
		if ( cut>0 && len-cut>2 ) sinShopCardText( hdc , card , SHOP_ICON_H+25 , szName+cut+1 , len-cut-2 , RGB(150,200,235) );
		sinShopNumber( szGold , sinShopItem[item].Price );
		wsprintf( szLine , "%s ouro" , szGold );
		sinShopCardText( hdc , card , SHOP_ICON_H+38 , szLine , lstrlen(szLine) ,
			sinShopItem[item].Price<=sinChar->Money ? RGB(255,205,60) : RGB(190,100,90) );
		sinNoticeButtonLabel( hdc , &sinShopBuy[cnt] , sinShopConfirm==item ? "CONFIRMAR" : "COMPRAR" );
	}
	if ( sinShopPages>1 ) {
		wsprintf( szLine , "P\341gina %d de %d" , sinShopPage+1 , sinShopPages );
		SetRect( &rc , sinShopPrev.right , sinShopPrev.top , sinShopNext.left , sinShopPrev.bottom );
		sinNoticeLabel( hdc , &rc , szLine , RGB(170,165,155) );
		sinNoticeButtonLabel( hdc , &sinShopPrev , "<" );
		sinNoticeButtonLabel( hdc , &sinShopNext , ">" );
	}
	SetRect( &rc , left , sinShopWindow.bottom-60 , sinShopWindow.right , sinShopWindow.bottom-40 );
	sinNoticeLabel( hdc , &rc , sinShopMsg , RGB(255,240,210) );
	sinNoticeButtonLabel( hdc , &sinShopPost , "DISTRIBUIDOR" );
	sinNoticeButtonLabel( hdc , &sinShopOk , "FECHAR" );
	sinNoticeButtonLabel( hdc , &sinShopCross , "X" );
	lpDDSBack->ReleaseDC( hdc );
	sinShopDrawInfo();
	dsDrawOffsetArray = OldArray;
}

// The updates and Premium Shop buttons, right after the HUD's last button (the X). Where the
// window has no room beside the HUD they are stacked, or else sit at the top of the screen.
#include "sinQuestList.h"

// Q and the quest button on the bottom bar
void sinQuest_Show()
{
	sinNoticeOpen = sinOptionOpen = sinShopOpen = sinHuntOpen = 0;
	sinQuestShow();
}

static void sinCornerDraw()
{
	HDC		hdc;
	int		w1 , w2 , w , x , y , OldArray;

	if ( sinNoticeOpen || sinOptionOpen || sinShopOpen || sinQuestOpen || sinHuntOpen ) return;
	lpDDSBack->GetDC( &hdc );
	SelectObject( hdc , sinBoldFont );
	w1 = sinNoticeWidth( hdc , NOTICE_NAME , lstrlen(NOTICE_NAME) )+24;
	w2 = sinNoticeWidth( hdc , SHOP_NAME , lstrlen(SHOP_NAME) )+24;
#ifdef PT_WEB
	w = sinNoticeWidth( hdc , HUNT_NAME , lstrlen(HUNT_NAME) )+24;
	if ( w>w2 ) w2 = w;
#endif
	lpDDSBack->ReleaseDC( hdc );

	// top right, stacked, just left of the target's portrait (playmain.cpp DrawEachPlayer: its
	// middle is at 92% of the width, it is WinSizeY*1.34/8+10 wide)
	w = w1>w2 ? w1 : w2;
	x = (int)( WinSizeX*0.92f ) - ( (int)( WinSizeY*1.34f/8 )+10 )/2 - 8 - w;
	y = 8;
	SetRect( &sinNoticeCorner , x , y , x+w , y+NOTICE_BUTTON_H );
	SetRect( &sinShopCorner , x , y+NOTICE_BUTTON_H+4 , x+w , y+NOTICE_BUTTON_H*2+4 );
	if ( sinNoticeCount<=0 ) SetRect( &sinNoticeCorner , 0 , 0 , 0 , 0 );

	OldArray = dsDrawOffsetArray;
	dsDrawOffsetArray = dsARRAY_TOP;
	if ( sinNoticeCount>0 ) sinNoticeSkin( &sinNoticeCorner );
	sinNoticeSkin( &sinShopCorner );
#ifdef PT_WEB
	SetRect( &sinHuntCorner , x , sinShopCorner.bottom+4 , x+w , sinShopCorner.bottom+4+NOTICE_BUTTON_H );
	sinNoticeSkin( &sinHuntCorner );
#endif
	lpDDSBack->GetDC( &hdc );
	SelectObject( hdc , sinBoldFont );
	SetBkMode( hdc , TRANSPARENT );
	if ( sinNoticeCount>0 ) sinNoticeButtonLabel( hdc , &sinNoticeCorner , NOTICE_NAME );
	sinNoticeButtonLabel( hdc , &sinShopCorner , SHOP_NAME );
#ifdef PT_WEB
	if ( AutoHunt_Active() ) sinNoticeLabel( hdc , &sinHuntCorner , HUNT_NAME , RGB(150,230,130) );		// green: hunting
	else sinNoticeButtonLabel( hdc , &sinHuntCorner , HUNT_NAME );
#endif
	lpDDSBack->ReleaseDC( hdc );
	dsDrawOffsetArray = OldArray;
}

int sinNotice_Open();
// M: the area the character is in, as large as the screen allows, over the running game.
// The old world screen stays behind its button.
smTEXTUREHANDLE *GetFieldMapPicture( int n , RECT *lpBounds );
int SetFullZoomMap( int IsSet );

// M: the current area on the "Mapa Guia". web\guide.js draws it (parchment picture,
// NPCs, exits); this side only tells it the area, its gates and where the players are.
#ifdef PT_WEB
static int	sinMapOpen = 0;
static sFIELD	*sinMapField = 0;

static void sinMapClose()
{
	sinMapOpen = 0;
	EM_ASM({ if ( window.ptGuide ) window.ptGuide.close(); });
}

// areas closed to the character's level: no way leads through them
static void sinMapLevels()
{
	sFIELD	*lpTo;
	int		cnt , out;

	for( cnt=0;cnt<FIELD_MAX;cnt++ ) {
		lpTo = &sField[cnt];
		if ( lpTo->szNameMap[0] && lpTo->LimitLevel>lpCurPlayer->smCharInfo.Level )
			EM_ASM({ window.ptGuide.level( UTF8ToString($0) , $1 ); } , lpTo->szNameMap , lpTo->LimitLevel );
		for( out=0;out<lpTo->WarpGateCount;out++ ) {
			sWARPGATE *lpGate = &lpTo->WarpGate[out];
			if ( lpGate->OutGateCount && lpGate->OutGate[0].lpsField!=lpTo && lpGate->LimitLevel>lpCurPlayer->smCharInfo.Level )
				EM_ASM({ window.ptGuide.level( UTF8ToString($0) , $1 ); } , lpGate->OutGate[0].lpsField->szNameMap , lpGate->LimitLevel );
		}
	}
}

// The area the player is in: its name, what the picture covers and the ways out
static int sinMapSend()
{
	RECT	rc;
	sFIELD	*lpField , *lpTo;
	int		cnt , out;

	if ( !lpCurPlayer || lpCurPlayer->OnStageField<0 || !GetFieldMapPicture( lpCurPlayer->OnStageField , &rc ) ) return FALSE;
	lpField = StageField[ lpCurPlayer->OnStageField ];
	if ( !lpField->szNameMap[0] || rc.right<=rc.left || rc.bottom<=rc.top ) return FALSE;
	sinMapField = lpField;

	EM_ASM({ window.ptGuide.map( UTF8ToString($0) , $1 , $2 , $3 , $4 ); } , lpField->szNameMap ,
		rc.left>>FLOATNS , rc.top>>FLOATNS , rc.right>>FLOATNS , rc.bottom>>FLOATNS );

	sinMapLevels();
	for( cnt=0;cnt<lpField->GateCount;cnt++ ) {
		lpTo = lpField->FieldGate[cnt].lpsField;
		if ( lpTo ) EM_ASM({ window.ptGuide.exit( $0 , $1 , UTF8ToString($2) , 0 ); } ,
			lpField->FieldGate[cnt].x , lpField->FieldGate[cnt].z , lpTo->szNameMap );
	}
	for( cnt=0;cnt<lpField->WarpGateCount;cnt++ ) {		// portals to another area
		for( out=0;out<lpField->WarpGate[cnt].OutGateCount;out++ ) {
			lpTo = lpField->WarpGate[cnt].OutGate[out].lpsField;
			if ( lpTo && lpTo!=lpField ) {
				EM_ASM({ window.ptGuide.exit( $0 , $1 , UTF8ToString($2) , 1 ); } ,
					lpField->WarpGate[cnt].x>>FLOATNS , lpField->WarpGate[cnt].z>>FLOATNS , lpTo->szNameMap );
				break;
			}
		}
	}
	return TRUE;
}

// for AutoHunt.cpp, before it asks the page for a way
void sinMapWays()
{
	EM_ASM({ if ( window.ptGuide ) window.ptGuide.levels(); });
	if ( EM_ASM_INT({ return window.ptGuide ? 1 : 0; }) ) sinMapLevels();
}

int sinMapShow()
{
	if ( sinMapOpen ) {
		sinMapClose();
		return TRUE;
	}
	if ( !EM_ASM_INT({ return window.ptGuide ? 1 : 0; }) || !sinMapSend() ) return FALSE;
	sinNoticeOpen = sinOptionOpen = sinShopOpen = sinQuestOpen = sinHuntOpen = 0;
	sinMapOpen = 1;
	return TRUE;
}

// every frame: the window follows the player
static void sinMapDraw()
{
	extern int DispInterface;
	int		cnt , result;

	if ( !sinMapOpen ) return;
	if ( !DispInterface || sinNotice_Open() || !lpCurPlayer || lpCurPlayer->OnStageField<0 ||
		( StageField[ lpCurPlayer->OnStageField ]!=sinMapField && !sinMapSend() ) ) {
		sinMapClose();
		return;
	}
	for( cnt=0;cnt<InterfaceParty.PartyMemberCount;cnt++ ) {
		if ( InterfaceParty.PartyMember[cnt].ChrCode==lpCurPlayer->dwObjectSerial ) continue;
		EM_ASM({ window.ptGuide.member( $0 , $1 , UTF8ToString( $2 ) ); } , InterfaceParty.PartyMember[cnt].CharacterPos.x>>FLOATNS ,
			InterfaceParty.PartyMember[cnt].CharacterPos.z>>FLOATNS , InterfaceParty.PartyMember[cnt].Name );
	}
	result = EM_ASM_INT({ return window.ptGuide.frame( $0 , $1 , $2 ); } ,
		lpCurPlayer->pX>>FLOATNS , lpCurPlayer->pZ>>FLOATNS , lpCurPlayer->Angle.y&ANGCLIP );
	if ( result!=1 ) sinMapOpen = 0;
	if ( result==3 ) AutoWalk_Start();		// "Ir ate aqui"
	if ( result==2 ) SetFullZoomMap( 1 );		// "Mapa-mundi"
}

#include "sinQuestCard.h"
#else
int sinMapShow() { return FALSE; }
#endif

int sinShop_IsOpen() { return sinShopOpen; }

int sinNotice_Open()
{
	return sinShopOpen || sinOptionOpen || sinQuestOpen || sinHuntOpen || (sinNoticeCount>0 && sinNoticeOpen);
}

int sinNotice_KeyDown( int key )
{
#ifdef PT_WEB
	if ( sinMapOpen && !sinNotice_Open() && key==VK_ESCAPE ) {
		sinMapClose();
		return TRUE;
	}
	if ( AutoWalk_Active() && !sinNotice_Open() && key==VK_ESCAPE ) {
		AutoWalk_Cancel();
		return TRUE;
	}
#endif
	if ( !sinNotice_Open() ) return FALSE;		// open: no key reaches the game
	if ( key>='1' && key<='3' && !(sinShopOpen && sinShopTyping) ) return FALSE;	// except the potion hotkeys
	if ( sinQuestOpen ) {
		if ( key==VK_ESCAPE || key==VK_RETURN || key=='Q' ) sinQuestOpen = 0;
		if ( key==VK_LEFT || key==VK_PRIOR ) sinQuestTurn( -1 );
		if ( key==VK_RIGHT || key==VK_NEXT ) sinQuestTurn( 1 );
		return TRUE;
	}
	if ( sinShopOpen ) {
		if ( key==VK_ESCAPE && sinShopFind[0] ) { sinShopFind[0] = 0; sinShopSearch(); }
		else if ( key==VK_RETURN && sinShopTyping ) sinShopTyping = 0;
		else if ( key==VK_ESCAPE || key==VK_RETURN ) sinShopOpen = 0;
		if ( key==VK_LEFT || key==VK_PRIOR ) sinShopTurn( -1 );
		if ( key==VK_RIGHT || key==VK_NEXT ) sinShopTurn( 1 );
		return TRUE;
	}
	if ( sinHuntOpen ) {
		if ( key==VK_ESCAPE || key==VK_RETURN ) sinHuntOpen = 0;
		return TRUE;
	}
	if ( sinOptionOpen ) {
		if ( key==VK_ESCAPE || key==VK_RETURN ) sinOptionOpen = 0;
		return TRUE;
	}
	if ( key==VK_ESCAPE || key==VK_RETURN ) sinNoticeClose();
	if ( key==VK_LEFT ) sinNoticeTurn( 1 );
	if ( key==VK_RIGHT ) sinNoticeTurn( -1 );
	return TRUE;
}

// typed text while a window is open: the shop's search box
void sinNotice_Char( int c )
{
	int len = lstrlen( sinShopFind );

	if ( !sinShopOpen ) return;
	if ( c==VK_BACK ) {
		if ( len ) { sinShopFind[len-1] = 0; sinShopSearch(); }
		return;
	}
	if ( c<32 || c>126 || len>=(int)sizeof(sinShopFind)-1 ) return;
	// outside the box a letter starts a search; the digits are the potion hotkeys
	if ( !sinShopTyping && !( (c|32)>='a' && (c|32)<='z' ) ) return;
	sinShopTyping = 1;
	sinShopFind[len] = (char)c;
	sinShopFind[len+1] = 0;
	sinShopSearch();
}

void sinNotice_Wheel( int delta )
{
	if ( sinShopOpen ) sinShopTurn( delta>0 ? -1 : 1 );
	if ( sinQuestOpen ) sinQuestTurn( delta>0 ? -1 : 1 );
}

int sinNotice_LButtonDown()
{
	if ( sinQuestMiniShown() && sinNoticeInside( &sinQuestMore ) ) {
		sinQuest_Show();
		return TRUE;
	}
	if ( sinQuestOpen ) {
		sinQuestClick();
		return TRUE;
	}
	if ( sinShopOpen ) {		// the Premium Shop takes every click
		sinShopClick();
		return TRUE;
	}
	if ( sinOptionOpen ) {		// the Settings window takes every click
		sinOptionClick();
		return TRUE;
	}
#ifdef PT_WEB
	if ( sinHuntOpen ) {
		sinHuntClick();
		return TRUE;
	}
	if ( !sinNoticeOpen && sinNoticeInside( &sinHuntCorner ) ) {
		sinHuntOpen = 1;
		return TRUE;
	}
#endif
	if ( !sinNoticeOpen && sinNoticeInside( &sinShopCorner ) ) {
		sinShopShow();
		return TRUE;
	}
	if ( sinNoticeCount<=0 ) return FALSE;
	if ( sinNoticeOpen ) {			// the window takes every click
		if ( sinNoticeInside( &sinNoticeButton ) || sinNoticeInside( &sinNoticeCross ) ) sinNoticeClose();
		else if ( sinNoticeInside( &sinNoticeOlder ) ) sinNoticeTurn( 1 );
		else if ( sinNoticeInside( &sinNoticeNewer ) ) sinNoticeTurn( -1 );
		return TRUE;
	}
	if ( !sinNoticeInside( &sinNoticeCorner ) ) return FALSE;
	sinNoticeOpen = 1;
	sinNoticePage = 0;
	sinNoticeLaidOut = 0;
	return TRUE;
}

void sinNoticeDraw()
{
	HDC		hdc;
	int		cnt , left , top , bottom , older , newer;
	int		OldArray;
	RECT	rcName , rcPage;
	char	szPage[240];
	sinNOTICE_ROW *row;

	if ( sinNoticeCount<0 ) sinNoticeLoad();
	if ( !sinNoticeCount || !sinNoticeOpen ) return;
	if ( sinNoticeLaidOut!=WinSizeX ) {
		lpDDSBack->GetDC( &hdc );
		SelectObject( hdc , sinBoldFont );
		sinNoticeLayout( hdc );
		lpDDSBack->ReleaseDC( hdc );
	}
	left = sinNoticeWindow.left;
	top = sinNoticeWindow.top;
	bottom = sinNoticeButton.top-20;	// rows starting below this do not fit
	older = sinNoticePage<sinNoticeCount-1;
	newer = sinNoticePage>0;

	OldArray = dsDrawOffsetArray;
	dsDrawOffsetArray = dsARRAY_TOP;		// plain screen coordinates
	if ( sinNoticeOpen ) {
		lpD3DDevice->BeginScene();
		sinNoticeFill( RGBA_MAKE( 0,0,0,150 ) , 0 , 0 , WinSizeX , WinSizeY );
		// the frame's inside is nearly clear: darken behind the text, down to the leather panel
		sinNoticeFill( RGBA_MAKE( 10,9,8,200 ) , left+8 , top+8 , sinNoticeWindow.right-left-16 , sinNoticeWindow.bottom-top-46 );
		sinNoticeFrame( &sinNoticeWindow );
		dsDrawTexImage( MatSod2Box[9] , left+7 , top+37 , sinNoticeWindow.right-left-14 , 16 , 255 );
		for( cnt=0;cnt<sinNoticeRowCount;cnt++ ) {
			row = &sinNoticeRow[cnt];
			if ( row->kind==1 && top+96+row->y<bottom )
				sinNoticeFill( RGBA_MAKE( 222,190,120,255 ) , left+30 , top+102+row->y , 4 , 4 );
		}
		lpD3DDevice->EndScene();

		if ( older ) sinNoticeSkin( &sinNoticeOlder );
		if ( newer ) sinNoticeSkin( &sinNoticeNewer );
		sinNoticeSkin( &sinNoticeHelp );
		sinNoticeSkin( &sinNoticeButton );
	}

	lpDDSBack->GetDC( &hdc );
	SelectObject( hdc , sinBoldFont );
	SetBkMode( hdc , TRANSPARENT );
	if ( sinNoticeOpen ) {
		SetRect( &rcName , left , top+8 , sinNoticeWindow.right , top+38 );
		sinNoticeLabel( hdc , &rcName , NOTICE_NAME , RGB(255,220,140) );
		SetRect( &rcPage , sinNoticeOlder.right , sinNoticeOlder.top , sinNoticeNewer.left , sinNoticeOlder.bottom );
		wsprintf( szPage , "%s  (%d/%d)" , sinNoticeText[sinNoticeFirst[sinNoticePage]] ,
			sinNoticeCount-sinNoticePage , sinNoticeCount );
		sinNoticeLabel( hdc , &rcPage , szPage , RGB(255,240,210) );
		for( cnt=0;cnt<sinNoticeRowCount;cnt++ ) {
			row = &sinNoticeRow[cnt];
			if ( top+96+row->y>=bottom ) break;
			SetTextColor( hdc , row->kind ? RGB(228,228,232) : RGB(255,205,110) );
			dsTextLineOut( hdc , left+( row->kind ? 44 : 24 ) , top+96+row->y , row->text , row->len );
		}
		if ( older ) sinNoticeButtonLabel( hdc , &sinNoticeOlder , NOTICE_OLDER );
		if ( newer ) sinNoticeButtonLabel( hdc , &sinNoticeNewer , NOTICE_NEWER );
		sinNoticeButtonLabel( hdc , &sinNoticeButton , NOTICE_OK );
		sinNoticeLabel( hdc , &sinNoticeHelp , NOTICE_SUPPORT , RGB(150,135,115) );		// not yet
		sinNoticeButtonLabel( hdc , &sinNoticeCross , "X" );
	}
	lpDDSBack->ReleaseDC( hdc );
	dsDrawOffsetArray = OldArray;
}

void sinDraw()
{
	
	lpD3DDevice->SetRenderState( D3DRENDERSTATE_ALPHABLENDENABLE, TRUE );  
	lpD3DDevice->SetRenderState( D3DRENDERSTATE_DESTBLEND, D3DBLEND_INVSRCALPHA );
	lpD3DDevice->SetRenderState( D3DRENDERSTATE_SRCBLEND, D3DBLEND_SRCALPHA );

    lpD3DDevice->BeginScene();
		DrawSub();
	lpD3DDevice->EndScene();

	dsDrawOffsetArray = dsARRAY_BOTTOM;

	///////////캐릭터 스테이터스 
	lpD3DDevice->BeginScene();    
		cCharStatus.Draw();
	lpD3DDevice->EndScene();
	cCharStatus.DrawCharText();  


	dsDrawOffsetArray = dsARRAY_TOP;
	//프리미엄 서비스 아이템
	lpD3DDevice->BeginScene(); 
		chaPremiumitem.DrawUp();
	lpD3DDevice->EndScene();


	dsDrawOffsetArray = dsARRAY_BOTTOM;

	///////////스킬 
	lpD3DDevice->BeginScene();
		cSkill.Draw();			 
	lpD3DDevice->EndScene();

	dsDrawOffsetArray = dsARRAY_TOP;
	lpD3DDevice->BeginScene();
		cSkill.DrawUp();
	lpD3DDevice->EndScene();
	

	dsDrawOffsetArray = dsARRAY_BOTTOM;
	///////////인벤토리 
	lpD3DDevice->BeginScene();
		cInvenTory.Draw();		
	lpD3DDevice->EndScene(); 
	cInvenTory.DrawInvenText();   
	
	dsDrawOffsetArray = dsARRAY_TOP;

	///////////상점 
	
	lpD3DDevice->BeginScene(); 
		cShop.Draw();			
	lpD3DDevice->EndScene();
	cShop.DrawShopText(); 
	
	
	///////////트레이드 
	lpD3DDevice->BeginScene();
		cTrade.Draw();			
	lpD3DDevice->EndScene();
	cTrade.DrawTradeText();


	dsDrawOffsetArray = dsARRAY_BOTTOM;	
	///////////인터페이스
	lpD3DDevice->BeginScene();
		cInterFace.Draw();		
	lpD3DDevice->EndScene();
	cInterFace.DrawInterText();
	
	///////////아이템 
	lpD3DDevice->BeginScene();
		cItem.Draw();			
	lpD3DDevice->EndScene();
	cItem.DrawItemText();          


	dsDrawOffsetArray = dsARRAY_TOP;
	///////////신바람 도우미 
	lpD3DDevice->BeginScene();   
		cSinHelp.Draw();
	lpD3DDevice->EndScene();
	cSinHelp.DrawText();

	///////////신바람 위프게이트
	lpD3DDevice->BeginScene();   
		cSinWarpGate.Draw();
	lpD3DDevice->EndScene();
	cSinWarpGate.DrawText();

	///////////인터페이스 이펙트 
	sinDrawInterEffect();

	//ktj :임시
	dsDrawOffsetArray = dsARRAY_TOP;
	void ktj_imsi_clanMENU_Draw();
	ktj_imsi_clanMENU_Draw();



	//DrawMenuFlame(); //함수 안에서 BeginScene 과 EndScene을 한다 
	
	
	dsDrawOffsetArray = dsARRAY_BOTTOM;

	
	//텍스트는 렌더링한후 찍어준다 
	sinDrawText();

	dsDrawOffsetArray = dsARRAY_TOP;
	///////////신바람 도우미 펫
	lpD3DDevice->BeginScene();   
	cHelpPet.Draw(); 
	lpD3DDevice->EndScene();
	cHelpPet.DrawText();


	//신바람 Sod2
	lpD3DDevice->BeginScene();    
	cSinSod2.Draw(); 
	lpD3DDevice->EndScene();
	cSinSod2.DrawText();

	//공성전  
	lpD3DDevice->BeginScene(); 
		chaSiege.Draw();		
	lpD3DDevice->EndScene();
	chaSiege.DrawText();

	//퀘스트  
	lpD3DDevice->BeginScene(); 
		chaQuest.Draw();
	lpD3DDevice->EndScene();

	//프리미엄 서비스 아이템
	lpD3DDevice->BeginScene(); 
		chaPremiumitem.Draw();
	lpD3DDevice->EndScene();
	chaPremiumitem.DrawText();


	///////////메세지 박스 
	lpD3DDevice->BeginScene(); 
		cMessageBox.Draw();		
	lpD3DDevice->EndScene();
	cMessageBox.DrawMessageText();
#ifdef PT_WEB
	sinMapDraw();
#endif
	sinCornerDraw();
	sinNoticeDraw();
#ifdef PT_WEB
	sinHuntDraw();
#endif
	sinOptionDraw();
	sinShopDraw();
	sinQuestMiniDraw();
	sinQuestDraw();
#ifdef PT_WEB
	sinQuestCard();
#endif

	dsDrawOffsetArray = dsARRAY_TOP;

	if(lpD3DDevice){ 
		lpD3DDevice->BeginScene();
			DrawCursor();
		lpD3DDevice->EndScene();
	}	
	
}

//텍스트를 찍어준다
void sinDrawText()
{

	cSkill.DrawSkillText();		   	
	sinTestDrawText();             //테스트 메세지 
	EffectTestDrawText();		   //이펙트 테스트 DrawTest;
	EffectTestDrawText2();
/*
	HDC	hdc;
	lpDDSBack->GetDC( &hdc );
	SelectObject( hdc, sinFont);
    SetBkMode( hdc, TRANSPARENT );
	SetTextColor( hdc, RGB(255,255,255) );
	if(smConfig.DebugMode){
		dsTextLineOut(hdc,0,0,"i",1);
	}
	lpDDSBack->ReleaseDC( hdc );
*/

}
/*----------------------------------------------------------------------------*
*			마우스다운  , 키입력  , 마우스 무브등의 메세지를 받는다 
*-----------------------------------------------------------------------------*/	
void sinProc(int Message)
{

	switch(Message)
	{ 
	case SINLBUTTONDOWN:
		if(sinbaram_Stop)return; 
		cInvenTory.CheckMousePotionNumForm();               //마우스 물약을체크하고
		cMessageBox.LButtonDown(pCursorPos.x,pCursorPos.y); //메세지 박스
		cSinSod2.LButtonDown(pCursorPos.x,pCursorPos.y);    //신바람 Sod2
		if(sinMessageBoxShowFlag && !MyShopExpBox && !nName )return;   //홍보문구 입력때문에 날치기 땜빵 ㅠ.ㅠ 크흑 // 장별 - 입력창
		cInterFace.LButtonDown(pCursorPos.x,pCursorPos.y);  //인터페이스 
		cCharStatus.LButtonDown(pCursorPos.x,pCursorPos.y); //캐릭터 스테이터스 
		cInvenTory.LButtonDown(pCursorPos.x,pCursorPos.y);  //인벤토리 
		cSkill.LButtonDown(pCursorPos.x,pCursorPos.y);      //스킬 
		cTrade.LButtonDown(pCursorPos.x,pCursorPos.y);      //트레이드 
		cItem.LButtonDown(pCursorPos.x,pCursorPos.y);       //아이템 
		cShop.LButtonDown(pCursorPos.x,pCursorPos.y);       //상점 
		cSin3D.LButtonDown(pCursorPos.x,pCursorPos.y);      //신바람 3D
		cSinHelp.LButtonDown(pCursorPos.x,pCursorPos.y);    //신바람 도우미
		cSinWarpGate.LButtonDown(pCursorPos.x,pCursorPos.y);//신바람 워프게이트
		cHelpPet.LButtonDown(pCursorPos.x,pCursorPos.y);    //신바람 펫 도우미
		cInvenTory.ReFormMousePotionNum();                  //인증해준다 

		//하군.. 
		chaSiege.LButtonDown(pCursorPos.x,pCursorPos.y);
		chaQuest.LButtonDown(pCursorPos.x,pCursorPos.y);
		chaPremiumitem.LButtonDown(pCursorPos.x,pCursorPos.y);
	break;
	case SINLBUTTONUP:
		if(sinbaram_Stop)return;
		cMessageBox.LButtonUp(pCursorPos.x,pCursorPos.y);   //메세지 박스 
		if(sinMessageBoxShowFlag)return;
		cInterFace.LButtonUp(pCursorPos.x,pCursorPos.y);    //인터페이스 
		cCharStatus.LButtonUp(pCursorPos.x,pCursorPos.y);   //캐릭터 스테이터스 
		cInvenTory.LButtonUp(pCursorPos.x,pCursorPos.y);    //인벤토리 
		cShop.LButtonUp(pCursorPos.x,pCursorPos.y);		    //상점 
		cSkill.LButtonUp(pCursorPos.x,pCursorPos.y);	    //스킬 
		cTrade.LButtonUp(pCursorPos.x,pCursorPos.y);	    //트레이드 
		cSin3D.LButtonUp(pCursorPos.x,pCursorPos.y);        //신바람 3D
		cSinHelp.LButtonUp(pCursorPos.x,pCursorPos.y);      //신바람 도우미
		cSinWarpGate.LButtonUp(pCursorPos.x,pCursorPos.y);  //신바람 워프게이트
		cHelpPet.LButtonUp(pCursorPos.x,pCursorPos.y);      //신바람 펫 도우미
		cSinSod2.LButtonUp(pCursorPos.x,pCursorPos.y);      //신바람 Sod2
		//공성전 테스트
		chaSiege.LButtonUp(pCursorPos.x,pCursorPos.y);
	break;

	case SINRBUTTONDOWN:
		if(MyShopSendButton)return;
		if(sinbaram_Stop)return;
		cMessageBox.RButtonDown(pCursorPos.x,pCursorPos.y); //메세지 박스 
		if(sinMessageBoxShowFlag)return;
		cInterFace.RButtonDown(pCursorPos.x,pCursorPos.y);  //인터페이스 
		cCharStatus.RButtonDown(pCursorPos.x,pCursorPos.y); //캐릭터 스테이터스 
		cShop.RButtonDown(pCursorPos.x,pCursorPos.y);       //상점 
		cInvenTory.RButtonDown(pCursorPos.x,pCursorPos.y);  //인벤토리 
		cSkill.RButtonDown(pCursorPos.x,pCursorPos.y);      //스킬 
		cTrade.RButtonDown(pCursorPos.x,pCursorPos.y);      //트레이드 
		cItem.RButtonDown(pCursorPos.x,pCursorPos.y);       //아이템 
		cSin3D.RButtonDown(pCursorPos.x,pCursorPos.y);      //신바람 3D
		cSinHelp.RButtonDown(pCursorPos.x,pCursorPos.y);    //신바람 도우미
		cSinWarpGate.RButtonDown(pCursorPos.x,pCursorPos.y);//신바람 워프게이트
		cHelpPet.RButtonDown(pCursorPos.x,pCursorPos.y);    //신바람 펫 도우미
		cSinSod2.RButtonDown(pCursorPos.x,pCursorPos.y);    //신바람 Sod2

	break;

	case SINRBUTTONUP:
		if(sinbaram_Stop)return;
		cMessageBox.RButtonUp(pCursorPos.x,pCursorPos.y);   //메세지 박스 
		if(sinMessageBoxShowFlag)return;		
		cInterFace.RButtonUp(pCursorPos.x,pCursorPos.y);    //인터페이스 
		cCharStatus.RButtonUp(pCursorPos.x,pCursorPos.y);   //캐릭터 스테이터스 
		cInvenTory.RButtonUp(pCursorPos.x,pCursorPos.y);    //인벤토리 
		cShop.RButtonUp(pCursorPos.x,pCursorPos.y);		    //상점 
		cSkill.RButtonUp(pCursorPos.x,pCursorPos.y);	    //스킬 
		cTrade.RButtonUp(pCursorPos.x,pCursorPos.y);	    //트레이드 
		cMessageBox.RButtonUp(pCursorPos.x,pCursorPos.y);   //메세지 박스 
		cSin3D.RButtonUp(pCursorPos.x,pCursorPos.y);        //신바람 3D
		cSinHelp.RButtonUp(pCursorPos.x,pCursorPos.y);      //신바람 도우미
		cSinWarpGate.RButtonUp(pCursorPos.x,pCursorPos.y);  //신바람 워프게이트
		cHelpPet.RButtonUp(pCursorPos.x,pCursorPos.y);		//신바람 펫 도우미
		cSinSod2.RButtonUp(pCursorPos.x,pCursorPos.y);		//신바람 Sod2
	break;

	case SINMOUSEMOVE:

	break;
	
	case SINKEYDOWN:
		if(sinbaram_Stop)return;
		cMessageBox.KeyDown();   //메세지 박스 
		if(sinMessageBoxShowFlag)return;

		cInterFace.KeyDown();    //인터페이스 
		cCharStatus.KeyDown();   //캐릭터 스테이터스 
		cInvenTory.KeyDown();    //인벤토리 
		cShop.KeyDown();		 //상점 
		cSkill.KeyDown();	     //스킬 
		cTrade.KeyDown();	     //트레이드 
		cSin3D.KeyDown();		 //신바람 3D 
		cSinHelp.KeyDown();		 //신바람 도우미
		cSinWarpGate.KeyDown();  //신바람 워프게이트
		cHelpPet.KeyDown();      //신바람 키다운
		cSinSod2.KeyDown();		 //신바람 Sod2
		chaSiege.KeyDown();

		

		/////////////////////////////펑션 키 
		if(sinGetKeyClick('X')){
			cHelpPet.PetMessage("*System",3);
			if(!ExitButtonClick)ExitButtonClick =1;
			else ExitButtonClick = 0;
			cInterFace.CheckAllBox(SIN_SYSTEM); //창을 하나만 띄운다 
		}
		if(sinGetKeyClick('R')){
			cHelpPet.PetMessage("*RunAndWalk",3);
			if(cInterFace.sInterFlags.RunFlag)cInterFace.sInterFlags.RunFlag = 0;
			else cInterFace.sInterFlags.RunFlag =1;
		}
		if(sinGetKeyClick(VK_TAB)){
			cHelpPet.PetMessage("*Mini_Map",3);
			if(cInterFace.sInterFlags.MapOnFlag)cInterFace.sInterFlags.MapOnFlag = 0;
			else cInterFace.sInterFlags.MapOnFlag = 1;
		}
		if(sinGetKeyClick('Z')){
			cInterFace.sInterFlags.CameraAutoFlag++;
			if(cInterFace.sInterFlags.CameraAutoFlag > 2)cInterFace.sInterFlags.CameraAutoFlag = 0;

		}
		if(sinGetKeyClick('D')){
			cHelpPet.PetMessage("*Party",3);
			ShowParty();
		}
		if(sinGetKeyClick('Q')){
			cHelpPet.PetMessage("*Quest",3);
			ShowQuest();
		}

		if(sinGetKeyClick(VK_SPACE)){ //창을 닫아준다 
			cMessageBox.CloseMessage();
			if(!cCraftItem.OpenFlag && !cAging.OpenFlag && !SmeltingItem.OpenFlag && !ManufactureItem.m_OpenFlag || !cMixtureReset.OpenFlag) //에이징과 믹스아이템이 닫혀있을때만 ESC가 먹는다 // 석지용 - 믹스쳐 리셋 창 추가
				cInterFace.CheckAllBox(SIN_ALL_CLOSE); //창을 다 닫아준다 

		}
		if(smConfig.DebugMode){ // 수치를 보기위한 테스트 키    
			if(sinGetKeyClick('T') && sinGetKeyClick(VK_CONTROL) ){
				if(sinTestFlag)sinTestFlag = 0;
				else sinTestFlag = 1;
			}

			if(sinGetKeyClick('F') && sinGetKeyClick(VK_CONTROL) ){ //가짜 상점  
				if(cShop.OpenFlag == SIN_CLOSE)cShop.OpenFlag = SIN_OPEN; 
				else cShop.OpenFlag = SIN_CLOSE;
			
			}
			if(sinGetKeyClick('G') && sinGetKeyClick(VK_CONTROL) ){ //가짜 조합 
				if(cCraftItem.OpenFlag== SIN_CLOSE)cCraftItem.OpenFlag = SIN_OPEN; 
				else cCraftItem.OpenFlag = SIN_CLOSE;
			}
			if(sinGetKeyClick('H') && sinGetKeyClick(VK_CONTROL) ){ //가짜 에이징 
				if(cCraftItem.ForceFlag== SIN_CLOSE)cCraftItem.ForceFlag = SIN_OPEN; 
				else cCraftItem.ForceFlag = SIN_CLOSE;
			}
			//if(sinGetKeyClick('J') && sinGetKeyClick(VK_CONTROL) ){ //가짜 창고 
			//	if(cCraftItem.ForceFlag== SIN_CLOSE)cCraftItem.ForceFlag = SIN_OPEN; 
			//	else cCraftItem.ForceFlag = SIN_CLOSE;
			//}
			//if(sinGetKeyClick('K') && sinGetKeyClick(VK_CONTROL) ){ //가짜 스킬  
			//	if(SkillMasterFlag== SIN_CLOSE)SkillMasterFlag = SIN_OPEN; 
			//	else SkillMasterFlag = SIN_CLOSE;
			//}

		}
#ifdef _SINBARAM_TEST
		sinTestKey(); //테스트 키 (빌드시에는 실행하지 않는다)
#endif


	break;

	}

}

/*----------------------------------------------------------------------------*
*							    게임 종료 									  *
*-----------------------------------------------------------------------------*/	
void sinClose()
{
	//ktj : 웹db용 임시설정함수.  =============================== start
	void clanMENU_close();
	clanMENU_close();
	//=========================================================== end

	CloseSub();			 //서브메인 종료 
	cInvenTory.Close();  //인벤토리 종료 
	cCharStatus.Close(); //캐릭터 스테이터스 종료 
	cInterFace.Close();  //인터페이스 종료 
	cItem.Close();       //아이템 종료
	cSkill.Close();		 //스킬창 종료 
	cShop.Close();		 //상점 종료 
	cTrade.Close();
	cMessageBox.Close(); //메세지 박스 종료 
	cSin3D.Close();
	cSinHelp.Close();    //신바람 도우미
	cSinWarpGate.Close();//신바람 워프게이트
	cHelpPet.Close();	 //신바람 펫도우미
	cSinSod2.Close();	 //신바람 Sod2
	//박철호 : 2005-11-21 오후 9:00:31
	cPCBANGPet.Close();	
}

