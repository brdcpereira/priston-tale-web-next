// AutoHunt.h - "Auto Caça (Beta)" (web client): see AutoHunt.cpp
#ifdef PT_WEB

#define HUNT_POTS		3			// HP, stamina (RES), mana
#define HUNT_DROPS		7			// gold, potions, weapons and armour, jewels, sheltoms, crystals, the rest
#define HUNT_GROUP		2			// takes party invitations by itself; follows the leader and attacks the same monster
#define HUNT_CROWD_MAX	8			// the most monsters a skill can wait for

enum { HUNT_SKILL_NONE , HUNT_SKILL_TARGET , HUNT_SKILL_AROUND , HUNT_SKILL_BUFF };

int AutoHunt_Active();
void AutoHunt_Set( int on );
int AutoHunt_Pot( int kind );					// drink below this percentage; 0: never
void AutoHunt_PotStep( int kind , int step );
int AutoHunt_SkillKind( int index );			// of sinSkill.UseSkill[index]; NONE: not learned, or not for hunting
int AutoHunt_SkillUse( int index );				// 0: never; a buff: 1; an attack: with this many monsters close by
void AutoHunt_SkillStep( int index , int step );
int AutoHunt_Drop( int kind );					// picked up from the ground?
void AutoHunt_DropFlip( int kind );
int AutoHunt_Group( int kind );					// of HUNT_GROUP
void AutoHunt_GroupFlip( int kind );
int AutoHunt_Joins();							// a party invitation now is accepted without asking
int AutoHunt_SkillClash( int index );			// a chosen buff that cancels an earlier chosen one: not cast with it
const char *AutoHunt_Status();					// in Portuguese, for the window
struct sSKILL *AutoHunt_Skill();				// the skill of the coming attack (PlayPat3D), or 0
void AutoHunt_Main();

#endif
