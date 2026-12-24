/* pygame opens its window without asking for the full resolution of a
   Retina screen.  The picture would be drawn at a third of the size and
   blown up again.  This header is put in front of display.c on iOS. */
#include <SDL.h>
#define SDL_CreateWindow(title, x, y, w, h, flags) \
    SDL_CreateWindow(title, x, y, w, h, (flags) | SDL_WINDOW_ALLOW_HIGHDPI)
