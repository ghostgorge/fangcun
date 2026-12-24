/* Starts Python inside the app and hands over to fangcun/main.py.

   Everything lies next to each other in the iOS bundle, or in the folder
   MainActivity.java unpacks to on Android:
     python/lib/python3.13   standard library
     app/                    fangcun/ and the Python half of pygame/       */

#include <Python.h>
#include <SDL.h>
#include <SDL_main.h>
#include <stdio.h>
#include <stdlib.h>
#ifdef __ANDROID__
#include <unistd.h>
#endif

#define MODULES(X) \
    X(base) X(color) X(constants) X(rect) X(surflock) X(rwobject) \
    X(bufferproxy) X(math) X(surface) X(display) X(draw) X(event) X(key) \
    X(mouse) X(joystick) X(time) X(image) X(mask) X(transform) \
    X(pixelcopy) X(pixelarray) X(newbuffer) X(font) X(mixer) X(mixer_music)

#define DECLARE(name) PyMODINIT_FUNC PyInit_pygame_##name(void);
MODULES(DECLARE)

#if defined(HOST_TEST_HOME) && !defined(TEST_HOOK)
#define TEST_HOOK 1
#endif

static const char *RUN =
    "import runpy\n"
    "runpy.run_module('fangcun.main', run_name='__main__')\n";

static void fail(const char *what)
{
    SDL_Log("fangcun: %s", what);
    SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_ERROR, "FANGCUN", what, NULL);
}

static int add_path(PyConfig *config, const char *base, const char *tail)
{
    char path[2048];
    wchar_t *wide;
    PyStatus status;
    snprintf(path, sizeof path, "%s%s", base, tail);
    wide = Py_DecodeLocale(path, NULL);
    if (!wide)
        return -1;
    status = PyWideStringList_Append(&config->module_search_paths, wide);
    PyMem_RawFree(wide);
    return PyStatus_Exception(status) ? -1 : 0;
}

int main(int argc, char *argv[])
{
    PyPreConfig pre;
    PyConfig config;
    PyStatus status;
    char base[1024], home[2048];
    int code;

#ifdef __ANDROID__
    const char *files = SDL_AndroidGetInternalStoragePath();
    if (files) {
        snprintf(base, sizeof base, "%s/game/", files);
        setenv("ANDROID_PRIVATE", files, 1);     /* see fangcun/ui/device.py */
    }
#else
    char *files = SDL_GetBasePath();
    if (files)
        snprintf(base, sizeof base, "%s", files);
#endif
    if (!files) {
        fail("The app does not find its own folder");
        return 1;
    }
#define REGISTER(name) \
    PyImport_AppendInittab("pygame." #name, PyInit_pygame_##name);
    MODULES(REGISTER)

    PyPreConfig_InitIsolatedConfig(&pre);
    pre.utf8_mode = 1;
    status = Py_PreInitialize(&pre);
    if (PyStatus_Exception(status)) {
        fail(status.err_msg);
        return 1;
    }
    PyConfig_InitIsolatedConfig(&config);
    config.write_bytecode = 0;                /* the bundle is read-only */
    config.buffered_stdio = 0;
    config.module_search_paths_set = 1;
#ifdef HOST_TEST_HOME
    snprintf(home, sizeof home, "%s", HOST_TEST_HOME);
    add_path(&config, HOST_TEST_HOME, "/lib/python3.13");
    add_path(&config, HOST_TEST_HOME, "/lib/python3.13/lib-dynload");
#else
    snprintf(home, sizeof home, "%spython", base);
    add_path(&config, base, "python/lib/python3.13");
    add_path(&config, base, "python/lib/python3.13/lib-dynload");
#endif
    add_path(&config, base, "app");
    status = PyConfig_SetBytesString(&config, &config.home, home);
    if (!PyStatus_Exception(status))
        status = PyConfig_SetBytesArgv(&config, argc, argv);
    if (!PyStatus_Exception(status))
        status = Py_InitializeFromConfig(&config);
    PyConfig_Clear(&config);
    if (PyStatus_Exception(status)) {
        fail(status.err_msg ? status.err_msg : "Python did not start");
        return 1;
    }
#ifdef TEST_HOOK                           /* e.g. one of fangcun/tools */
    if (getenv("FANGCUN_RUN"))
        RUN = getenv("FANGCUN_RUN");
#endif
    code = PyRun_SimpleString(RUN);
    if (code)
        fail("The game stopped with an error, see startup.log");
#ifdef __ANDROID__
    _exit(code ? 1 : 0);    /* Python cannot start twice in one process */
#endif
    return code ? 1 : 0;
}
