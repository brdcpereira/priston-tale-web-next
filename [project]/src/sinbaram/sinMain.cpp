/*----------------------------------------------------------------------------*
*	파일명 :  sinMain.cpp 
*	하는일 :  신바람 메인 
*	작성일 :  최종업데이트 12월 
*	적성자 :  박상열 
*-----------------------------------------------------------------------------*/	
#define _SINBARAM_TEST   //빌드시에는 항상 꺼준다 

#include "sinLinkHeader.h"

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
static int sinNoticeFit( HDC hdc , const char *text , int maxW )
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

	h = 90 + maxY + 68;				// name, page row, rows, buttons
	if ( h>WinSizeY-20 ) h = WinSizeY-20;
	x = (WinSizeX-w)/2;
	top = (WinSizeY-h)/2;
	SetRect( &sinNoticeWindow , x , top , x+w , top+h );
	SetRect( &sinNoticeCross , x+w-38 , top+10 , x+w-10 , top+38 );
	SetRect( &sinNoticeOlder , x+16 , top+52 , x+126 , top+76 );
	SetRect( &sinNoticeNewer , x+w-126 , top+52 , x+w-16 , top+76 );
	SetRect( &sinNoticeHelp , WinSizeX/2-170 , top+h-48 , WinSizeX/2-10 , top+h-16 );
	SetRect( &sinNoticeButton , WinSizeX/2+10 , top+h-48 , WinSizeX/2+170 , top+h-16 );

	// the closed button: top centre (the top right corner shows the targeted monster or player)
	len = sinNoticeWidth( hdc , NOTICE_NAME , lstrlen(NOTICE_NAME) )+24;
	SetRect( &sinNoticeCorner , (WinSizeX-len)/2 , 4 , (WinSizeX+len)/2 , 30 );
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
static void sinNoticeBox( DWORD Color , DWORD Border , const RECT *lpRect )
{
	int w = lpRect->right-lpRect->left , h = lpRect->bottom-lpRect->top;
	sinNoticeFill( Border , lpRect->left-1 , lpRect->top-1 , w+2 , h+2 );
	sinNoticeFill( Color , lpRect->left , lpRect->top , w , h );
}

static void sinNoticeButtonBox( const RECT *lpRect )
{
	sinNoticeBox( sinNoticeInside( lpRect ) ? RGBA_MAKE( 160,120,55,255 ) : RGBA_MAKE( 105,80,42,255 ) ,
		RGBA_MAKE( 222,190,120,255 ) , lpRect );
}

// text centred in a box
static void sinNoticeLabel( HDC hdc , const RECT *lpRect , const char *text , COLORREF Color )
{
	SetTextColor( hdc , Color );
	dsTextLineOut( hdc , ( lpRect->left+lpRect->right-sinNoticeWidth( hdc , text , lstrlen(text) ) )/2 ,
		( lpRect->top+lpRect->bottom )/2-7 , text , lstrlen(text) );
}

int sinNotice_Open()
{
	return sinNoticeCount>0 && sinNoticeOpen;
}

int sinNotice_KeyDown( int key )
{
	if ( !sinNotice_Open() ) return FALSE;		// open: no key reaches the game
	if ( key==VK_ESCAPE || key==VK_RETURN ) sinNoticeClose();
	if ( key==VK_LEFT ) sinNoticeTurn( 1 );
	if ( key==VK_RIGHT ) sinNoticeTurn( -1 );
	return TRUE;
}

int sinNotice_LButtonDown()
{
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
	if ( !sinNoticeCount ) return;
	if ( sinNoticeLaidOut!=WinSizeX ) {
		lpDDSBack->GetDC( &hdc );
		SelectObject( hdc , sinBoldFont );
		sinNoticeLayout( hdc );
		lpDDSBack->ReleaseDC( hdc );
	}
	left = sinNoticeWindow.left;
	top = sinNoticeWindow.top;
	bottom = sinNoticeButton.top-8;		// rows below this do not fit
	older = sinNoticePage<sinNoticeCount-1;
	newer = sinNoticePage>0;

	lpD3DDevice->BeginScene();
	if ( sinNoticeOpen ) {
		sinNoticeFill( RGBA_MAKE( 0,0,0,150 ) , 0 , 0 , WinSizeX , WinSizeY );
		sinNoticeBox( RGBA_MAKE( 16,16,24,245 ) , RGBA_MAKE( 222,190,120,230 ) , &sinNoticeWindow );
		sinNoticeFill( RGBA_MAKE( 222,190,120,110 ) , left+24 , top+44 , sinNoticeWindow.right-left-48 , 1 );
		for( cnt=0;cnt<sinNoticeRowCount;cnt++ ) {
			row = &sinNoticeRow[cnt];
			if ( row->kind==1 && top+90+row->y<bottom )
				sinNoticeFill( RGBA_MAKE( 222,190,120,255 ) , left+30 , top+96+row->y , 4 , 4 );
		}
		if ( sinNoticeInside( &sinNoticeCross ) )
			sinNoticeFill( RGBA_MAKE( 150,60,50,255 ) , sinNoticeCross.left , sinNoticeCross.top , 28 , 28 );
		if ( older ) sinNoticeButtonBox( &sinNoticeOlder );
		if ( newer ) sinNoticeButtonBox( &sinNoticeNewer );
		sinNoticeButtonBox( &sinNoticeButton );
		sinNoticeBox( RGBA_MAKE( 40,40,48,255 ) , RGBA_MAKE( 110,110,120,255 ) , &sinNoticeHelp );
	}
	else
		sinNoticeBox( sinNoticeInside( &sinNoticeCorner ) ? RGBA_MAKE( 60,48,28,240 ) : RGBA_MAKE( 16,16,24,215 ) ,
			RGBA_MAKE( 222,190,120,200 ) , &sinNoticeCorner );
	lpD3DDevice->EndScene();

	OldArray = dsDrawOffsetArray;
	dsDrawOffsetArray = dsARRAY_TOP;		// plain screen coordinates
	lpDDSBack->GetDC( &hdc );
	SelectObject( hdc , sinBoldFont );
	SetBkMode( hdc , TRANSPARENT );
	if ( sinNoticeOpen ) {
		SetRect( &rcName , left , top+10 , sinNoticeWindow.right , top+40 );
		sinNoticeLabel( hdc , &rcName , NOTICE_NAME , RGB(255,220,140) );
		SetRect( &rcPage , sinNoticeOlder.right , sinNoticeOlder.top , sinNoticeNewer.left , sinNoticeOlder.bottom );
		wsprintf( szPage , "%s  (%d/%d)" , sinNoticeText[sinNoticeFirst[sinNoticePage]] ,
			sinNoticeCount-sinNoticePage , sinNoticeCount );
		sinNoticeLabel( hdc , &rcPage , szPage , RGB(255,240,210) );
		for( cnt=0;cnt<sinNoticeRowCount;cnt++ ) {
			row = &sinNoticeRow[cnt];
			if ( top+90+row->y>=bottom ) break;
			SetTextColor( hdc , row->kind ? RGB(228,228,232) : RGB(255,205,110) );
			dsTextLineOut( hdc , left+( row->kind ? 44 : 24 ) , top+90+row->y , row->text , row->len );
		}
		if ( older ) sinNoticeLabel( hdc , &sinNoticeOlder , NOTICE_OLDER , RGB(255,240,210) );
		if ( newer ) sinNoticeLabel( hdc , &sinNoticeNewer , NOTICE_NEWER , RGB(255,240,210) );
		sinNoticeLabel( hdc , &sinNoticeButton , NOTICE_OK , RGB(255,240,210) );
		sinNoticeLabel( hdc , &sinNoticeHelp , NOTICE_SUPPORT , RGB(150,150,160) );
		sinNoticeLabel( hdc , &sinNoticeCross , "X" , RGB(255,220,140) );
	}
	else
		sinNoticeLabel( hdc , &sinNoticeCorner , NOTICE_NAME , RGB(255,220,140) );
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
	sinNoticeDraw();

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

