# The game as one native program for phones: Python comes ready-made, SDL and
# pygame are compiled in.  There is no ready-made pygame for iOS or Android.
#
#   iOS       an app bundle, finished by ../ios/build.sh
#   Android   libmain.so for SDL's activity, finished by ../android/build.sh
#   HOST_TEST the same program for the computer at hand, which is the
#             quickest way to find out whether it all holds together
cmake_minimum_required(VERSION 3.24)
file(STRINGS ${CMAKE_CURRENT_SOURCE_DIR}/../../__init__.py VERSION_LINE
     REGEX "^__version__")
string(REGEX MATCH "[0-9.]+" GAME_VERSION "${VERSION_LINE}")
project(fangcun VERSION ${GAME_VERSION} LANGUAGES C CXX)
if(APPLE)
  enable_language(OBJC)
endif()

option(HOST_TEST "build for this computer instead of a phone" OFF)
option(TEST_HOOK "let $FANGCUN_RUN replace the game, for tests" OFF)
set(DEPS "" CACHE PATH "folder filled by fetch.sh")
set(PG ${DEPS}/pygame/src_c)

# ------------------------------------------------------------------- SDL
set(CMAKE_POLICY_VERSION_MINIMUM 3.5)      # freetype asks for an old one
set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)
set(SDL_SHARED OFF CACHE BOOL "" FORCE)
set(SDL_STATIC ON CACHE BOOL "" FORCE)
set(SDL_TEST OFF CACHE BOOL "" FORCE)
set(SDL2_DISABLE_INSTALL ON CACHE BOOL "" FORCE)
add_subdirectory(${DEPS}/SDL2 SDL2 EXCLUDE_FROM_ALL)

set(SDL2TTF_VENDORED ON CACHE BOOL "" FORCE)
set(SDL2TTF_HARFBUZZ OFF CACHE BOOL "" FORCE)
set(SDL2TTF_SAMPLES OFF CACHE BOOL "" FORCE)
set(SDL2TTF_INSTALL OFF CACHE BOOL "" FORCE)
add_subdirectory(${DEPS}/SDL2_ttf SDL2_ttf EXCLUDE_FROM_ALL)

set(SDL2MIXER_VENDORED OFF CACHE BOOL "" FORCE)
set(SDL2MIXER_SAMPLES OFF CACHE BOOL "" FORCE)
set(SDL2MIXER_INSTALL OFF CACHE BOOL "" FORCE)
set(SDL2MIXER_CMD OFF CACHE BOOL "" FORCE)
foreach(codec FLAC MOD MP3 MIDI OPUS WAVPACK GME)
  set(SDL2MIXER_${codec} OFF CACHE BOOL "" FORCE)
endforeach()
set(SDL2MIXER_VORBIS STB CACHE STRING "" FORCE)   # the music is Ogg Vorbis
add_subdirectory(${DEPS}/SDL2_mixer SDL2_mixer EXCLUDE_FROM_ALL)

# ---------------------------------------------------------------- Python
if(HOST_TEST)
  find_package(Python3 3.13 EXACT REQUIRED COMPONENTS Development.Embed)
  add_library(python INTERFACE)
  target_link_libraries(python INTERFACE Python3::Python)
elseif(ANDROID)
  set(PY ${DEPS}/python-android)
  add_library(python INTERFACE)
  target_include_directories(python INTERFACE ${PY}/include/python3.13)
  target_link_libraries(python INTERFACE
    ${PY}/jniLibs/${ANDROID_ABI}/libpython3.13.so)
else()
  if(CMAKE_OSX_SYSROOT MATCHES "[Ss]imulator")
    set(SLICE ${DEPS}/Python.xcframework/ios-arm64_x86_64-simulator)
  else()
    set(SLICE ${DEPS}/Python.xcframework/ios-arm64)
  endif()
  add_library(python INTERFACE)
  target_include_directories(python INTERFACE ${SLICE}/include/python3.13)
  target_link_options(python INTERFACE -F${SLICE} -framework Python)
endif()

# ---------------------------------------------------------------- pygame
# Every module is an extension of its own with its own copy of the tables
# that connect it to the others.  In one program those would clash, so each
# gets the names of its tables prefixed.
set(SLOTS base rect cdrom joystick display surface surflock event rwobject
    pixelarray color math)
set(MODULE_OBJECTS)

function(pygame_module name init)
  list(TRANSFORM ARGN PREPEND ${PG}/)
  add_library(pg_${name} OBJECT ${ARGN})
  target_include_directories(pg_${name} PRIVATE ${PG} ${PG}/include)
  target_link_libraries(pg_${name} PRIVATE python SDL2::SDL2-static
                        SDL2_ttf::SDL2_ttf-static
                        SDL2_mixer::SDL2_mixer-static)
  foreach(slot ${SLOTS})
    target_compile_definitions(pg_${name} PRIVATE
                               _PGSLOTS_${slot}=pg_${name}_slots_${slot})
  endforeach()
  target_compile_definitions(pg_${name} PRIVATE
                             PyInit_${init}=PyInit_pygame_${name}
                             _NO_MMX_FOR_X86_64=1 SDL2=1)
  target_compile_options(pg_${name} PRIVATE -w -fvisibility=hidden)
  set(MODULE_OBJECTS ${MODULE_OBJECTS} $<TARGET_OBJECTS:pg_${name}>
      PARENT_SCOPE)
endfunction()

pygame_module(base base base.c)
pygame_module(color color color.c)
pygame_module(constants constants constants.c)
pygame_module(rect rect rect.c)
pygame_module(surflock surflock surflock.c)
pygame_module(rwobject rwobject rwobject.c)
pygame_module(bufferproxy bufferproxy bufferproxy.c)
pygame_module(math math math.c)
pygame_module(surface surface surface.c alphablit.c surface_fill.c
              simd_blitters_sse2.c simd_blitters_avx2.c)
pygame_module(display display display.c)
pygame_module(draw draw draw.c)
pygame_module(event event event.c)
pygame_module(key key key.c)
pygame_module(mouse mouse mouse.c)
pygame_module(joystick joystick joystick.c)
pygame_module(time time time.c)
pygame_module(image image image.c)
pygame_module(mask mask mask.c bitmask.c)
pygame_module(transform transform transform.c rotozoom.c scale2x.c
              scale_mmx.c)
pygame_module(pixelcopy pixelcopy pixelcopy.c)
pygame_module(pixelarray pixelarray pixelarray.c)
pygame_module(newbuffer newbuffer newbuffer.c)
pygame_module(font font font.c)
pygame_module(mixer mixer mixer.c)
pygame_module(mixer_music mixer_music music.c)

if(IOS)
  target_compile_options(pg_display PRIVATE
    -include ${CMAKE_CURRENT_SOURCE_DIR}/highdpi.h)
endif()

# --------------------------------------------------------------- the app
if(ANDROID)
  add_library(main SHARED main.c ${MODULE_OBJECTS})
  set(APP main)
else()
  add_executable(fangcun main.c ${MODULE_OBJECTS})
  set(APP fangcun)
endif()
if(TEST_HOOK)
  target_compile_definitions(${APP} PRIVATE TEST_HOOK=1)
endif()

# All of SDL, also what pygame does not call: the Java half of SDL and the
# game's clipboard look functions up by name.
if(APPLE)
  target_link_options(${APP} PRIVATE
    -Wl,-force_load,$<TARGET_FILE:SDL2-static> -Wl,-export_dynamic)
else()
  target_link_options(${APP} PRIVATE -Wl,--whole-archive
    $<TARGET_FILE:SDL2-static> -Wl,--no-whole-archive)
  set_target_properties(${APP} PROPERTIES ENABLE_EXPORTS ON)
endif()
target_link_libraries(${APP} PRIVATE python SDL2::SDL2main
                      SDL2::SDL2-static SDL2_ttf::SDL2_ttf-static
                      SDL2_mixer::SDL2_mixer-static)
if(IOS)
  # what Xcode would write into the Info.plist
  if(CMAKE_OSX_SYSROOT MATCHES "[Ss]imulator")
    set(IOS_PLATFORM iPhoneSimulator)
  else()
    set(IOS_PLATFORM iPhoneOS)
  endif()
  string(TOLOWER ${IOS_PLATFORM} IOS_SDK)
  execute_process(COMMAND xcrun --sdk ${IOS_SDK} --show-sdk-version
                  OUTPUT_VARIABLE IOS_SDK_VERSION
                  OUTPUT_STRIP_TRAILING_WHITESPACE)
  configure_file(${CMAKE_CURRENT_SOURCE_DIR}/../ios/Info.plist.in
                 ${CMAKE_BINARY_DIR}/Info.plist)
  set_target_properties(fangcun PROPERTIES
    MACOSX_BUNDLE ON
    MACOSX_BUNDLE_INFO_PLIST ${CMAKE_BINARY_DIR}/Info.plist)
  target_link_options(fangcun PRIVATE
    -Wl,-rpath,@executable_path/Frameworks)
endif()
