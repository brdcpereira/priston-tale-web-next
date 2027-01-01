// sinQuestCard.h - the quest card (web client): tells of a quest to take or to hand in, and its
// button walks the player to whoever waits for it. Included by sinMain.cpp, after sinQuestList.h.
// The page draws it (web\guide.js "ptQuest"); where the NPCs are is in data\guide\quest.json.
// The stages are the ones in HaQuest.cpp, sinQuest.cpp and sinChangeJob (sinSubMain.cpp).

int sinTier5On();		// sinSkill.cpp
int sinNotice_Open();

enum { CARD_TAKE , CARD_HAND , CARD_GO };		// take the quest, hand it in, see someone half way through it
enum { NPC_MOLLY = 1 , NPC_DFRAIN = 2 };		// these two have no number (*class in their .npc) on the server

static int sinQuestHas( DWORD CODE )		// how many of an item are in both bags
{
	int cnt , found = 0;

	for( cnt=0;cnt<INVENTORY_MAXITEM;cnt++ ) {
		if ( cInvenTory.InvenItem[cnt].Flag && cInvenTory.InvenItem[cnt].CODE==CODE ) found++;
		if ( cInvenTory.InvenItemTemp[cnt].Flag && cInvenTory.InvenItemTemp[cnt].CODE==CODE ) found++;
	}
	return found;
}

// the NPC to see now for quest q (their number on the server), 0: nobody, the quest is out in the field
static int sinQuestWho( int q , int state , int *Card )
{
	const sQUEST_LINE *line = &sinQuestLine[q];
	int tems = JOB_IS_TEMPSKRON(sinChar->JOB_CODE) , master = tems ? 1003 : 1004 , step;

	*Card = state==QS_OPEN ? CARD_TAKE : CARD_HAND;
	switch( line->Kind ) {
	case QL_BEGINNER:
		if ( line->Done==QUESTBIT_FURYOFPHANTOM ) {
			step = chaQuest.sHaQuest100LV.State;
			return state==QS_OPEN || step==3 || step==8 ? 1013 : 0;
		}
		if ( state==QS_OPEN ) return 1014;
		step = chaQuest.sHaQuestElementary[q].State;
		switch( line->Done ) {
		case QUESTBIT_ELEMENTARY_A:	return step==2 ? 1014 : tems ? 1015 : 1016;
		case QUESTBIT_ELEMENTARY_B:	return step==3 ? 1014 : 0;
		case QUESTBIT_ELEMENTARY_C:	return tems ? 1018 : 1017;
		case QUESTBIT_ELEMENTARY_D:	return step==3 ? ( tems ? 1019 : 1020 ) : 0;
		case QUESTBIT_ELEMENTARY_E:	return step==3 ? 1021 : 0;
		case QUESTBIT_ELEMENTARY_F:	return step==3 ? 1014 : 0;
		case QUESTBIT_ELEMENTARY_G:	return sinQuestHas( sinQT1|sin16 ) ? 1022 : 0;
		}
		return 0;
	case QL_RANK:
		if ( line->Done==4 && !sinTier5On() ) return 0;
		if ( state==QS_OPEN ) {		// Morion's errand done: the master gives the rank
			if ( line->Done==1 && ( FindLastQuestCode( SIN_QUEST_CODE_CHANGEJOB2_NPC_M ) || FindLastQuestCode( SIN_QUEST_CODE_CHANGEJOB2_NPC_D ) ) ) *Card = CARD_HAND;
			return master;
		}
		if ( line->Done==1 && sinQuest_ChangeJob2.CODE ) {
			if ( !sinQuestHas( sinQT1|sin04 ) && !sinQuestHas( sinQT1|sin05 ) ) {
				if ( sinQuest_ChangeJob2.State>1 ) return 0;
				*Card = CARD_GO;
			}
			return sinQuest_ChangeJob2.CODE==SIN_QUEST_CODE_CHANGEJOB2_NPC_M ? NPC_MOLLY : NPC_DFRAIN;
		}
		if ( line->Done==1 ) return sinQuestHas( sinQT1|sin01 ) && sinQuestHas( sinQT1|sin02 ) && sinQuestHas( sinQT1|sin03 ) ? master : 0;
		if ( line->Done==2 ) return sinQuest_ChangeJob3.State==1 && sinQuestHas( sinQT1|sin06 )>=3 ? master : 0;
		if ( line->Done==3 ) {
			step = sinQuest_ChangeJob4.State;
			return step==2 || step==4 || step==6 || step==8 ? master : 0;
		}
		step = sinQuest_ChangeJob5.State;
		if ( step==7 ) *Card = CARD_GO;
		return step==7 || step==9 ? 2100 : step==2 || step==4 || step==6 || step==10 ? master : 0;
	case QL_LEVEL:
		switch( line->Done ) {
		case QUESTBIT_LEVEL_30:	return state==QS_OPEN || sinQuest_Level30.State==2 ? ( tems ? 1001 : 1002 ) : 0;
		case QUESTBIT_LEVEL_55:	return state==QS_OPEN || ( tems ? sinQuest_Level55.State : sinQuest_Level55_2.State )==2 ? master : 0;
		case QUESTBIT_LEVEL_70:	return state==QS_OPEN || sinQuest_Level70.State==2 ? 1005 : 0;
		case QUESTBIT_LEVEL_80:	return state==QS_OPEN || sinQuest_Level80.State==2 ? 1005 : 0;
		case QUESTBIT_LEVEL_85:
			if ( state==QS_OPEN ) return 1005;
			if ( sinQuest_Level85.State==1 ) *Card = CARD_GO;		// died: the priest starts it again
			return sinQuest_Level85.State==1 || sinQuest_Level85.State==3 ? 1005 : 0;
		case QUESTBIT_LEVEL_90:	return state==QS_OPEN || sinQuest_Level90.State==2 ? 1006 : 0;
		case QUESTBIT_LEVEL_80_2:
			if ( state==QS_OPEN ) return 1012;
			step = sinQuest_Level80_2.State;
			if ( step==1 ) *Card = CARD_GO;
			if ( step==2 && !( sinQuestHas( sinQT1|sin09 ) && sinQuestHas( sinQT1|sin10 ) && sinQuestHas( sinQT1|sin11 ) ) ) return 0;
			return step==4 ? 1012 : step>=1 && step<=3 ? 1011 : 0;
		case QUESTBIT_LEVEL_90_2:
			if ( state==QS_OPEN ) return 1012;
			step = sinQuest_Level90_2.State;
			if ( step==1 ) *Card = CARD_GO;
			return step==1 || step==3 ? 1013 : 0;
		}
	}
	return 0;
}

static int sinQuestBusy()		// a window of the game is open there: the card would cover it
{
	return sinMapOpen || sinNotice_Open() || AutoWalk_Active() || cSinHelp.sinGetHelpShowFlag() || cShop.OpenFlag || cMyShop.OpenFlag ||
		cCharShop.OpenFlag || cWareHouse.OpenFlag || cTrade.OpenFlag || cCraftItem.OpenFlag || cAging.OpenFlag || SmeltingItem.OpenFlag ||
		ManufactureItem.m_OpenFlag || cMixtureReset.OpenFlag || sSinWarpGate.ShowFlag || SkillMasterFlag;
}

static void sinQuestCard()
{
	extern int DispInterface;
	static DWORD	Next;
	static int		Shown;
	int		q , who = 0 , card = 0 , pick = -1 , running = FALSE;

	if ( dwPlayTime<Next && Next-dwPlayTime<1000 ) return;
	Next = dwPlayTime+250;
	if ( !EM_ASM_INT({ return window.ptQuest ? 1 : 0; }) ) return;
	if ( DispInterface && !sinQuestBusy() &&
		lpCurPlayer && lpCurPlayer->OnStageField>=0 && lpCurPlayer->MotionInfo && lpCurPlayer->MotionInfo->State!=CHRMOTION_STATE_DEAD &&
		StageField[ lpCurPlayer->OnStageField ] && StageField[ lpCurPlayer->OnStageField ]->szNameMap[0] ) {
		for( q=0;q<QUEST_LINES;q++ )
			if ( sinQuestState( q )==QS_ACTIVE ) {		// one quest at a time: no other can be taken meanwhile
				int c , w = sinQuestWho( q , QS_ACTIVE , &c );
				running = TRUE;
				if ( w && pick<0 ) { pick = q; who = w; card = c; }
			}
		for( q=0;!running && q<QUEST_LINES;q++ )
			if ( sinQuestState( q )==QS_OPEN && ( pick<0 || sinQuestLine[q].Level<sinQuestLine[pick].Level ) ) {
				int c , w = sinQuestWho( q , QS_OPEN , &c );
				if ( w && !EM_ASM_INT({ return window.ptQuest.off( $0 , $1 , $2 ); } , q , c , w ) ) { pick = q; who = w; card = c; }		// closed by the player: the next one
			}
	}
	if ( pick<0 ) {
		if ( Shown ) EM_ASM({ window.ptQuest.hide(); });
		Shown = FALSE;
		return;
	}
	const sQUEST_LINE *line = &sinQuestLine[pick];
	const char *what = !JOB_IS_TEMPSKRON(sinChar->JOB_CODE) && line->GoalM ? line->GoalM : line->Goal;
	Shown = TRUE;
	if ( !EM_ASM_INT({
			var text = function( p ) {
				var e = p;
				while ( HEAPU8[e] ) e++;
				return new TextDecoder( "windows-1252" ).decode( HEAPU8.slice( p , e ) );
			};
			return window.ptQuest.show( $0 , $1 , $2 , text( $3 ) , text( $4 ) );
		} , pick , card , who , line->Name , what ) ) return;
	// its button was pressed
	EM_ASM({ window.ptGuide.levels(); });
	sinMapLevels();
	if ( EM_ASM_INT({ return window.ptQuest.go( UTF8ToString($0) , $1 , $2 ); } , StageField[ lpCurPlayer->OnStageField ]->szNameMap ,
			lpCurPlayer->pX>>FLOATNS , lpCurPlayer->pZ>>FLOATNS ) ) {
		EM_ASM({ window.ptQuest.hide(); });
		Shown = FALSE;
		AutoWalk_Start( TRUE );
	}
}
