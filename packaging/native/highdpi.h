/* pygame opens its window without asking for the full resolution of a
   Retina screen.  The picture would be drawn at a third of the size and
   blown up again.  This header is put in front of display.c on iOS.

   The value is kept under a name of its own: pygame's pgcompat.h takes
   SDL_WINDOW_ALLOW_HIGHDPI for missing, because it is an enum and not a
   macro, and defines it as 0. */
#include <SDL.h>
enum { FANGCUN_HIGHDPI = SDL_WINDOW_ALLOW_HIGHDPI };
#define SDL_CreateWindow(title, x, y, w, h, flags) \
    SDL_CreateWindow(title, x, y, w, h, (flags) | FANGCUN_HIGHDPI)
