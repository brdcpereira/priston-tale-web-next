// sinQuestList.h - the Quests window: every quest, done or pending, with its details in Portuguese.
// Included by sinMain.cpp (it uses the window helpers there). Nothing is stored here: the status
// is read from the flags the game already saves with the character.

enum { QL_BEGINNER , QL_LEVEL , QL_RANK , QL_INFO };
enum { QS_ACTIVE , QS_OPEN , QS_LOCKED , QS_CLOSED , QS_DONE , QS_INFO };

struct sQUEST_LINE {
	int		Kind , Level;
	DWORD	Done;			// QL_BEGINNER/QL_LEVEL: bit in the log; QL_RANK: ChangeJob once done
	int		Need;			// index of the quest that must be done first, -1: none
	const char	*Name;
	const char	*Npc , *Goal;		// Tempskron
	const char	*NpcM , *GoalM;		// Morion, NULL: the same
	const char	*Reward;
};

// the order of the first eight is the order of chaQuest.sHaQuestElementary (Quest_A...)
static const sQUEST_LINE sinQuestLine[] = {
	{ QL_BEGINNER , 1 , QUESTBIT_ELEMENTARY_A , -1 , "O vigia exausto" ,
		"Guide Ran" , "Leve o bolo ao guardi\343o do armaz\351m Arent, em Ricarten, e volte ao Guide Ran." ,
		NULL , "Leve o bolo ao guardi\343o do armaz\351m Lavendar, em Pillai, e volte ao Guide Ran." , "Arma inicial" },
	{ QL_BEGINNER , 1 , QUESTBIT_ELEMENTARY_B , 0 , "Marcas do medo" ,
		"Guide Ran" , "Mate 5 Hopy e volte ao Guide Ran." , NULL , "Mate 5 Rabie e volte ao Guide Ran." , "Bracelete" },
	{ QL_BEGINNER , 1 , QUESTBIT_ELEMENTARY_C , 1 , "Entrega de doces" ,
		"Guide Ran" , "Leve o doce ao Ferreiro Goden, em Ricarten." , NULL , "Leve o doce ao Ferreiro Bartz, em Pillai." , "10 po\347\365es de cada tipo" },
	{ QL_BEGINNER , 1 , QUESTBIT_ELEMENTARY_D , 2 , "Colina dos Duendes" ,
		"Guide Ran" , "Mate 5 Hob Goblin e fale com o guarda de Ricarten." , NULL , "Mate 5 North Goblin e fale com o guarda de Pillai." , "1 amuleto e 2 an\351is" },
	{ QL_BEGINNER , 1 , QUESTBIT_ELEMENTARY_E , 3 , "Amea\347a Imortal" ,
		"Guide Ran" , "Mate 10 Skeleton e fale com o Ferreiro Ruga, em Ruinen." , NULL , "Mate 10 Corrupt e fale com o Ferreiro Ruga, em Ruinen." , "2 Force Orbs" },
	{ QL_BEGINNER , 1 , QUESTBIT_ELEMENTARY_F , 4 , "Desafio C\355clope" ,
		"Guide Ran" , "Mate 10 Cyclops e volte ao Guide Ran." , NULL , NULL , "20 po\347\365es de cada tipo" },
	{ QL_BEGINNER , 1 , QUESTBIT_ELEMENTARY_G , 5 , "O Martelo Perdido" ,
		"Guide Ran" , "Recupere com os Bargons o martelo do Ferreiro Umph, em Navisko." , NULL , NULL , "2 Force Orbs melhores" },
	{ QL_BEGINNER , 100 , QUESTBIT_FURYOFPHANTOM , -1 , "O Fantasma do F\372ria" ,
		"Royalmage Ray, em Pillai" , "Cumpra cinco tarefas de ca\347a e ven\347a o Fantasma do F\372ria em um duelo." , NULL , NULL , "1 arma lend\341ria \340 escolha" },

	{ QL_RANK , 20 , 1 , -1 , "Desafio de Classe (2\252 classe)" ,
		"Skill Master Verkan, em Ricarten" , "Traga os itens dos 3 Wolverines. Eles aparecem \340 noite." ,
		"Academia de Witchcraft, em Pillai" , "Fale com Molly ou Dfrain: junte 9 m\351is (Beedog) ou 7 \363leos (Devil Tree) e fa\347a o aging no frasco." , "2\252 linha de skills" },
	{ QL_RANK , 40 , 2 , 8 , "2\272 Desafio de Classe (3\252 classe)" ,
		"Skill Master" , "Com as skills anteriores aprendidas: consiga 3 Vamps com o Minig prata (\340 noite, em Navisko) e fa\347a o aging da arma da quest at\351 +3." , NULL , NULL , "3\252 linha de skills" },
	{ QL_RANK , 60 , 3 , 9 , "3\272 Desafio de Classe (4\252 classe)" ,
		"Skill Master" , "Com todas as skills aprendidas: duas ca\347adas com tempo, encontrar o Royal Amulet e vencer um duelo." , NULL , NULL , "4\252 linha de skills" },
	{ QL_RANK , 80 , 4 , 10 , "4\272 Desafio de Classe (5\252 classe)" ,
		"Skill Master e Elder Hosean" , "Com todas as skills aprendidas: tr\352s ca\347adas de 40 monstros com tempo, falar com Hosean e vencer Hestian em 7 minutos." , NULL , NULL , "5\252 linha de skills" },

	{ QL_LEVEL , 30 , QUESTBIT_LEVEL_30 , -1 , "Por ela" ,
		"Allya, em Ricarten" , "Mate 20 Bargon." , "Pillia, em Pillai" , NULL , "+5 pontos de status" },
	{ QL_LEVEL , 55 , QUESTBIT_LEVEL_55 , 12 , "A Caverna" ,
		"Skill Master Verkan, em Ricarten" , "Mate 20 Muffin na Caverna dos Cogumelos." ,
		"Raymon, em Pillai" , "Mate 20 Dire Bee na Caverna das Abelhas." , "+1 ponto de skill" },
	{ QL_LEVEL , 70 , QUESTBIT_LEVEL_70 , 13 , "Amizade de Michelle" ,
		"Priest of the temple, na entrada do Templo Maldito" , "Mate 10 Typhoon." , NULL , NULL , "+5 status e +1 skill" },
	{ QL_LEVEL , 80 , QUESTBIT_LEVEL_80 , 14 , "O F\372ria aprisionado" ,
		"Priest of the temple" , "Mate 5 Ratoo no 2\272 andar do Templo." , NULL , NULL , "+5 status e +2 skill" },
	{ QL_LEVEL , 85 , QUESTBIT_LEVEL_85 , 15 , "L\341grimas de Kh\341lia" ,
		"Priest of the temple" , "Mate 10 Grotesque sem morrer." , NULL , NULL , "Voc\352 passa a perder menos EXP ao morrer" },
	{ QL_LEVEL , 90 , QUESTBIT_LEVEL_90 , 16 , "A Vila de Eura" ,
		"Force Master, em Eura" , "Mate 10 Iron Fist." , NULL , NULL , "Sheltom Loytra: +40 de HP" },
	{ QL_LEVEL , 80 , QUESTBIT_LEVEL_80_2 , -1 , "Teste Real" ,
		"Knight Commander Derik, em Ricarten" , "Traga 3 Vamps (ouro, prata e bronze), que caem de chefes. Passe pelo civil Minuren, em Navisko, e volte a Derik." , NULL , NULL , "Pontos de status extras por n\355vel desde o 80" },
	{ QL_LEVEL , 90 , QUESTBIT_LEVEL_90_2 , -1 , "Desafio amargo" ,
		"Derik e Royalmage Ray" , "Mate 50 de um monstro forte sorteado. Se voc\352 morrer, a contagem recome\347a." , NULL , NULL , "Mais pontos de status por n\355vel desde o 90" },

	{ QL_INFO , 1 , 0 , -1 , "Asas (seis n\355veis)" ,
		"Inventor of Warpgate, em Ricarten" , "Entregue cristais e ouro. Metal: Hopy + Hob Goblin e 3.000. Prata: asa Metal + Hob Goblin + Decoy e 5.000. Ouro: Decoy + Bargon e 10.000. Diamante: Head Cutter + Figon e 20.000. Chaos: Figon + King Hopy e 40.000. Extreme: King Hopy + Hulk e 80.000." , NULL , NULL , "Asa melhor para usar no Warp Gate" },
};
#define QUEST_LINES		((int)(sizeof(sinQuestLine)/sizeof(sinQuestLine[0])))

#define QUEST_ROWS		14
#define QUEST_ROW_H		28
#define QUEST_LIST_W	340

static int	sinQuestOpen = 0 , sinQuestFilter = 0 , sinQuestPage = 0 , sinQuestPages = 1;
static int	sinQuestSel = 0 , sinQuestCount = 0 , sinQuestShown[QUEST_ROWS];
static RECT	sinQuestWindow , sinQuestCross , sinQuestOk , sinQuestPrev , sinQuestNext;
static RECT	sinQuestTab[3] , sinQuestRow[QUEST_ROWS] , sinQuestPanel;

// the running quest's record; *Now / *Goal: its kill counter, 0 when it has none
static int sinQuestRunning( int q , int *Now , int *Goal )
{
	sQUEST_CHANGEJOB3 *level = NULL;

	*Now = *Goal = 0;
	switch( sinQuestLine[q].Kind ) {
	case QL_BEGINNER:
		if ( sinQuestLine[q].Done==QUESTBIT_FURYOFPHANTOM ) return chaQuest.sHaQuest100LV.CODE!=0;
		if ( !chaQuest.sHaQuestElementary[q].CODE ) return FALSE;
		*Now = chaQuest.sHaQuestElementary[q].Monster[0];
		*Goal = chaQuest.sHaQuestElementary[q].Monster[1];
		return TRUE;
	case QL_RANK:
		if ( sinQuestLine[q].Done==1 ) return sinQuest_ChangeJob.CODE || sinQuest_ChangeJob2.CODE;
		if ( sinQuestLine[q].Done==2 ) return sinQuest_ChangeJob3.CODE!=0;
		if ( sinQuestLine[q].Done==3 ) return sinQuest_ChangeJob4.CODE!=0;
		return sinQuest_ChangeJob5.CODE!=0;
	case QL_LEVEL:
		switch( sinQuestLine[q].Done ) {
		case QUESTBIT_LEVEL_30:		level = &sinQuest_Level30;	break;
		case QUESTBIT_LEVEL_55:		level = JOB_IS_TEMPSKRON(sinChar->JOB_CODE) ? &sinQuest_Level55 : &sinQuest_Level55_2;	break;
		case QUESTBIT_LEVEL_70:		level = &sinQuest_Level70;	break;
		case QUESTBIT_LEVEL_80:		level = &sinQuest_Level80;	break;
		case QUESTBIT_LEVEL_85:		level = &sinQuest_Level85;	break;
		case QUESTBIT_LEVEL_90:		level = &sinQuest_Level90;	break;
		case QUESTBIT_LEVEL_80_2:	level = &sinQuest_Level80_2;	break;
		case QUESTBIT_LEVEL_90_2:	level = &sinQuest_Level90_2;	break;
		}
		if ( !level || !level->CODE ) return FALSE;
		*Now = level->Monster[0];
		*Goal = level->Monster[1];
		return TRUE;
	}
	return FALSE;
}

static int sinQuestDone( int q )
{
	if ( sinQuestLine[q].Kind==QL_BEGINNER ) return (haElementaryQuestLog & sinQuestLine[q].Done)!=0;
	if ( sinQuestLine[q].Kind==QL_LEVEL ) return (sinQuest_levelLog & sinQuestLine[q].Done)!=0;
	if ( sinQuestLine[q].Kind==QL_RANK ) return (DWORD)sinChar->ChangeJob>=sinQuestLine[q].Done;
	return FALSE;
}

static int sinQuestState( int q )
{
	int now , goal;

	if ( sinQuestLine[q].Kind==QL_INFO ) return QS_INFO;
	if ( sinQuestDone(q) ) return QS_DONE;
	if ( sinQuestRunning( q , &now , &goal ) ) return QS_ACTIVE;
	// the beginner quests end at level 39
	if ( sinQuestLine[q].Kind==QL_BEGINNER && sinQuestLine[q].Level<100 && sinChar->Level>39 ) return QS_CLOSED;
	if ( sinChar->Level<sinQuestLine[q].Level ) return QS_LOCKED;
	if ( sinQuestLine[q].Need>=0 && !sinQuestDone( sinQuestLine[q].Need ) ) return QS_LOCKED;
	return QS_OPEN;
}

static const char *sinQuestStateName( int state )
{
	static const char *name[] = { "Em andamento" , "Dispon\355vel" , "Bloqueada" , "Encerrada" , "Conclu\355da" , "Informa\347\343o" };
	return name[state];
}

static COLORREF sinQuestStateColor( int state )
{
	static const COLORREF color[] = { RGB(255,205,60) , RGB(150,215,255) , RGB(150,140,125) , RGB(190,100,90) , RGB(130,220,130) , RGB(200,195,185) };
	return color[state];
}

// filter 0: all, 1: pending, 2: done. The list is ordered by level.
static void sinQuestLayout()
{
	int cnt , level , found = 0 , w = 800 , h = 540 , x , y , state;

	sinQuestCount = 0;
	for( level=1;level<=100;level++ ) {
		for( cnt=0;cnt<QUEST_LINES;cnt++ ) {
			if ( sinQuestLine[cnt].Level!=level ) continue;
			state = sinQuestState( cnt );
			if ( sinQuestFilter==1 && (state==QS_DONE || state==QS_CLOSED || state==QS_INFO) ) continue;
			if ( sinQuestFilter==2 && state!=QS_DONE ) continue;
			if ( found/QUEST_ROWS==sinQuestPage ) sinQuestShown[sinQuestCount++] = cnt;
			found++;
		}
	}
	sinQuestPages = found ? (found+QUEST_ROWS-1)/QUEST_ROWS : 1;

	x = (WinSizeX-w)/2;
	y = (WinSizeY-h)/2;
	SetRect( &sinQuestWindow , x , y , x+w , y+h );
	SetRect( &sinQuestCross , x+w-34 , y+11 , x+w-12 , y+33 );
	for( cnt=0;cnt<3;cnt++ )
		SetRect( &sinQuestTab[cnt] , x+18+cnt*114 , y+48 , x+18+cnt*114+110 , y+48+NOTICE_BUTTON_H );
	for( cnt=0;cnt<QUEST_ROWS;cnt++ )
		SetRect( &sinQuestRow[cnt] , x+18 , y+78+cnt*QUEST_ROW_H , x+18+QUEST_LIST_W , y+78+cnt*QUEST_ROW_H+QUEST_ROW_H-2 );
	SetRect( &sinQuestPanel , x+28+QUEST_LIST_W , y+48 , x+w-18 , y+h-42 );
	SetRect( &sinQuestPrev , x+18 , y+h-35 , x+52 , y+h-35+NOTICE_BUTTON_H );
	SetRect( &sinQuestNext , x+18+QUEST_LIST_W-34 , y+h-35 , x+18+QUEST_LIST_W , y+h-35+NOTICE_BUTTON_H );
	SetRect( &sinQuestOk , x+w-200 , y+h-35 , x+w-40 , y+h-35+NOTICE_BUTTON_H );
}

// opens on the running quest, else on the first one that can be started
static void sinQuestShow()
{
	int cnt , sel = -1 , open = -1;

	for( cnt=0;cnt<QUEST_LINES;cnt++ ) {
		int state = sinQuestState( cnt );
		if ( state==QS_ACTIVE && sel<0 ) sel = cnt;
		if ( state==QS_OPEN && (open<0 || sinQuestLine[cnt].Level<sinQuestLine[open].Level) ) open = cnt;
	}
	sinQuestSel = sel>=0 ? sel : open>=0 ? open : 0;
	sinQuestFilter = sinQuestPage = 0;
	sinQuestOpen = 1;
	// the page that holds the selected quest
	for( sinQuestLayout();sinQuestPage<sinQuestPages;sinQuestPage++,sinQuestLayout() ) {
		for( cnt=0;cnt<sinQuestCount;cnt++ )
			if ( sinQuestShown[cnt]==sinQuestSel ) return;
	}
	sinQuestPage = 0;
}

static void sinQuestTurn( int step )
{
	int page = sinQuestPage+step;

	if ( page>=0 && page<sinQuestPages ) sinQuestPage = page;
}

static void sinQuestClick()
{
	int cnt;

	sinQuestLayout();
	if ( sinNoticeInside( &sinQuestOk ) || sinNoticeInside( &sinQuestCross ) ) {
		sinQuestOpen = 0;
		return;
	}
	for( cnt=0;cnt<3;cnt++ ) {
		if ( !sinNoticeInside( &sinQuestTab[cnt] ) ) continue;
		sinQuestFilter = cnt;
		sinQuestPage = 0;
		return;
	}
	if ( sinNoticeInside( &sinQuestPrev ) ) { sinQuestTurn( -1 ); return; }
	if ( sinNoticeInside( &sinQuestNext ) ) { sinQuestTurn( 1 ); return; }
	for( cnt=0;cnt<sinQuestCount;cnt++ )
		if ( sinNoticeInside( &sinQuestRow[cnt] ) ) sinQuestSel = sinQuestShown[cnt];
}

// a heading and its wrapped text; returns the y below them
static int sinQuestParagraph( HDC hdc , int y , const char *title , const char *text )
{
	int x = sinQuestPanel.left+14 , w = sinQuestPanel.right-sinQuestPanel.left-28 , len;

	SetTextColor( hdc , RGB(190,160,110) );
	dsTextLineOut( hdc , x , y , title , lstrlen(title) );
	y += 19;
	SetTextColor( hdc , RGB(228,228,232) );
	while( *text ) {
		len = sinNoticeFit( hdc , text , w );
		dsTextLineOut( hdc , x , y , text , len );
		y += 18;
		text += len;
		while( *text==' ' ) text++;
	}
	return y+12;
}

static void sinQuestDraw()
{
	HDC		hdc;
	int		cnt , q , y , OldArray , now , goal , state , morion;
	RECT	rc;
	char	szLine[160];
	const sQUEST_LINE *line;
	static const char *tab[3] = { "Todas" , "Pendentes" , "Conclu\355das" };

	if ( !sinQuestOpen ) return;
	sinQuestLayout();

	OldArray = dsDrawOffsetArray;
	dsDrawOffsetArray = dsARRAY_TOP;
	lpD3DDevice->BeginScene();
	sinNoticeFill( RGBA_MAKE( 10,9,8,235 ) , sinQuestWindow.left+8 , sinQuestWindow.top+8 , sinQuestWindow.right-sinQuestWindow.left-16 , sinQuestWindow.bottom-sinQuestWindow.top-16 );
	sinNoticeFrame( &sinQuestWindow );
	dsDrawTexImage( MatSod2Box[9] , sinQuestWindow.left+7 , sinQuestWindow.top+37 , sinQuestWindow.right-sinQuestWindow.left-14 , 16 , 255 );
	for( cnt=0;cnt<sinQuestCount;cnt++ ) {
		RECT *row = &sinQuestRow[cnt];
		sinNoticeFill( sinQuestShown[cnt]==sinQuestSel ? RGBA_MAKE( 92,70,42,255 ) : sinNoticeInside( row ) ? RGBA_MAKE( 48,38,26,255 ) : RGBA_MAKE( 24,20,16,255 ) ,
			row->left , row->top , row->right-row->left , row->bottom-row->top );
	}
	sinNoticeFill( RGBA_MAKE( 92,70,42,255 ) , sinQuestPanel.left , sinQuestPanel.top , sinQuestPanel.right-sinQuestPanel.left , sinQuestPanel.bottom-sinQuestPanel.top );
	sinNoticeFill( RGBA_MAKE( 16,13,10,255 ) , sinQuestPanel.left+1 , sinQuestPanel.top+1 , sinQuestPanel.right-sinQuestPanel.left-2 , sinQuestPanel.bottom-sinQuestPanel.top-2 );
	lpD3DDevice->EndScene();

	for( cnt=0;cnt<3;cnt++ ) sinNoticeSkin( &sinQuestTab[cnt] );
	if ( sinQuestPages>1 ) { sinNoticeSkin( &sinQuestPrev ); sinNoticeSkin( &sinQuestNext ); }
	sinNoticeSkin( &sinQuestOk );

	lpDDSBack->GetDC( &hdc );
	SelectObject( hdc , sinBoldFont );
	SetBkMode( hdc , TRANSPARENT );
	SetRect( &rc , sinQuestWindow.left , sinQuestWindow.top+8 , sinQuestWindow.right , sinQuestWindow.top+38 );
	sinNoticeLabel( hdc , &rc , "Quests" , RGB(255,220,140) );
	for( cnt=0;cnt<3;cnt++ )
		sinNoticeLabel( hdc , &sinQuestTab[cnt] , tab[cnt] ,
			cnt==sinQuestFilter ? RGB(255,220,140) : sinNoticeInside( &sinQuestTab[cnt] ) ? NOTICE_TEXT_HOVER : NOTICE_TEXT_IDLE );

	for( cnt=0;cnt<sinQuestCount;cnt++ ) {
		RECT *row = &sinQuestRow[cnt];
		q = sinQuestShown[cnt];
		state = sinQuestState( q );
		wsprintf( szLine , "Nv %d  %s" , sinQuestLine[q].Level , sinQuestLine[q].Name );
		SetTextColor( hdc , RGB(228,228,232) );
		dsTextLineOut( hdc , row->left+8 , row->top+6 , szLine , sinNoticeFit( hdc , szLine , QUEST_LIST_W-112 ) );
		SetTextColor( hdc , sinQuestStateColor( state ) );
		dsTextLineOut( hdc , row->right-8-sinNoticeWidth( hdc , sinQuestStateName(state) , lstrlen(sinQuestStateName(state)) ) , row->top+6 ,
			sinQuestStateName(state) , lstrlen(sinQuestStateName(state)) );
	}
	if ( !sinQuestCount ) {
		SetRect( &rc , sinQuestRow[0].left , sinQuestRow[0].top , sinQuestRow[0].right , sinQuestRow[0].bottom );
		sinNoticeLabel( hdc , &rc , "Nenhuma quest aqui ainda." , RGB(170,165,155) );
	}

	line = &sinQuestLine[sinQuestSel];
	state = sinQuestState( sinQuestSel );
	morion = !JOB_IS_TEMPSKRON(sinChar->JOB_CODE);
	y = sinQuestPanel.top+12;
	SetTextColor( hdc , RGB(255,220,140) );
	dsTextLineOut( hdc , sinQuestPanel.left+14 , y , line->Name , lstrlen(line->Name) );
	y += 22;
	wsprintf( szLine , "%s  -  n\355vel %d" , sinQuestStateName(state) , line->Level );
	SetTextColor( hdc , sinQuestStateColor( state ) );
	dsTextLineOut( hdc , sinQuestPanel.left+14 , y , szLine , lstrlen(szLine) );
	y += 30;
	y = sinQuestParagraph( hdc , y , "Com quem falar" , morion && line->NpcM ? line->NpcM : line->Npc );
	y = sinQuestParagraph( hdc , y , "O que fazer" , morion && line->GoalM ? line->GoalM : line->Goal );
	y = sinQuestParagraph( hdc , y , "Recompensa" , line->Reward );
	if ( state==QS_ACTIVE && sinQuestRunning( sinQuestSel , &now , &goal ) && goal>0 ) {
		wsprintf( szLine , "%d de %d" , now , goal );
		y = sinQuestParagraph( hdc , y , "Progresso" , szLine );
	}
	if ( state==QS_LOCKED ) {
		if ( line->Need>=0 && !sinQuestDone( line->Need ) )
			wsprintf( szLine , "Conclua antes: %s." , sinQuestLine[line->Need].Name );
		else
			wsprintf( szLine , "Chegue ao n\355vel %d." , line->Level );
		sinQuestParagraph( hdc , y , "Como liberar" , szLine );
	}
	if ( state==QS_CLOSED )
		sinQuestParagraph( hdc , y , "Aten\347\343o" , "As quests de iniciante s\363 podem ser feitas at\351 o n\355vel 39." );

	if ( sinQuestPages>1 ) {
		wsprintf( szLine , "P\341gina %d de %d" , sinQuestPage+1 , sinQuestPages );
		SetRect( &rc , sinQuestPrev.right , sinQuestPrev.top , sinQuestNext.left , sinQuestPrev.bottom );
		sinNoticeLabel( hdc , &rc , szLine , RGB(170,165,155) );
		sinNoticeButtonLabel( hdc , &sinQuestPrev , "<" );
		sinNoticeButtonLabel( hdc , &sinQuestNext , ">" );
	}
	sinNoticeButtonLabel( hdc , &sinQuestOk , "FECHAR" );
	sinNoticeButtonLabel( hdc , &sinQuestCross , "X" );
	lpDDSBack->ReleaseDC( hdc );
	dsDrawOffsetArray = OldArray;
}

// under the small quest panel (bottom-right anchored, like the panel): open the big window
static RECT	sinQuestMore;

static int sinQuestMiniShown()
{
	extern int DispInterface;

	if ( !DispInterface || sinQuestOpen || sinHuntOpen || sinNoticeOpen || sinOptionOpen || sinShopOpen || !InterfaceParty.QuestPanelOpen() )
		return FALSE;
	SetRect( &sinQuestMore , WinSizeX-165 , WinSizeY-219 , WinSizeX-35 , WinSizeY-219+NOTICE_BUTTON_H );
	return TRUE;
}

static void sinQuestMiniDraw()
{
	HDC		hdc;
	int		OldArray;

	if ( !sinQuestMiniShown() ) return;
	OldArray = dsDrawOffsetArray;
	dsDrawOffsetArray = dsARRAY_TOP;
	sinNoticeSkin( &sinQuestMore );
	lpDDSBack->GetDC( &hdc );
	SelectObject( hdc , sinBoldFont );
	SetBkMode( hdc , TRANSPARENT );
	sinNoticeButtonLabel( hdc , &sinQuestMore , "Expandir" );
	lpDDSBack->ReleaseDC( hdc );
	dsDrawOffsetArray = OldArray;
}
