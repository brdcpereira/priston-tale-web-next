// AutoWalk.h - "Ir até aqui": walks the player to a point of this or another area, around obstacles (web client)
#pragma once
#ifdef PT_WEB
void AutoWalk_Start();						// to the place the page keeps (web\guide.js "trip")
void AutoWalk_Cancel();
int  AutoWalk_Active();
void AutoWalk_Main();						// every tick, before the player's Main()
#endif
