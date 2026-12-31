// AutoHunt.h - "Auto Caça (Beta)" (web client): see AutoHunt.cpp
#ifdef PT_WEB

#define HUNT_POTS		3			// HP, stamina (RES), mana

int AutoHunt_Active();
void AutoHunt_Set( int on );
int AutoHunt_Pot( int kind );					// drink below this percentage; 0: never
void AutoHunt_PotStep( int kind , int step );
void AutoHunt_Main();

#endif
