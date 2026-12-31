// AutoWalk.h - "Ir até aqui": walks the player to a point of the map, around obstacles (web client)
#pragma once
#ifdef PT_WEB
void AutoWalk_Start( int x , int z );		// game units
void AutoWalk_Cancel();
int  AutoWalk_Active();
void AutoWalk_Main();						// every tick, before the player's Main()
#endif
