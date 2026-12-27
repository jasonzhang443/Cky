/* The program itself: a small shell around the Python that ships with the app.
   Being a real program, not a script, is what lets macOS and Windows show it under its own name.
   Without arguments it starts the app. With arguments it behaves like python, for the self-test. */
#ifdef _WIN32
#include <windows.h>
#include <stdlib.h>
#include <wchar.h>
__declspec(dllimport) int Py_Main(int argc, wchar_t **argv);

int WINAPI wWinMain(HINSTANCE a, HINSTANCE b, PWSTR c, int d) {
    static wchar_t *start[] = {NULL, L"-m", PACKAGE, NULL};
    (void)a; (void)b; (void)c; (void)d;
    if (__argc > 1) return Py_Main(__argc, __wargv);
    start[0] = __wargv[0];
    return Py_Main(3, start);
}
#else
#include <dlfcn.h>
#include <limits.h>
#include <mach-o/dyld.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(int argc, char **argv) {
    char raw[PATH_MAX], self[PATH_MAX], home[PATH_MAX + 64], lib[PATH_MAX + 128];
    uint32_t size = sizeof raw;
    if (_NSGetExecutablePath(raw, &size) || !realpath(raw, self)) return 1;
    snprintf(home, sizeof home, "%s", self);
    *strrchr(home, '/') = 0; /* Contents/MacOS */
    *strrchr(home, '/') = 0; /* Contents */
    strcat(home, "/Resources/python");
    snprintf(lib, sizeof lib, "%s/lib/libpython3.12.dylib", home);

    /* sitecustomize.py removes these again, so programs opened from the app do not inherit them. */
    unsetenv("PYTHONPATH");
    unsetenv("PYTHONSTARTUP");
    setenv("PYTHONHOME", home, 1);
    setenv("PYTHONNOUSERSITE", "1", 1);
    setenv("PYTHONSAFEPATH", "1", 1);
    setenv("PYTHONDONTWRITEBYTECODE", "1", 1); /* a new file inside the app would break its signature */

    void *python = dlopen(lib, RTLD_NOW | RTLD_GLOBAL);
    int (*run)(int, char **) = python ? (int (*)(int, char **))dlsym(python, "Py_BytesMain") : NULL;
    if (!run) { fprintf(stderr, "The app is damaged: %s\n", dlerror()); return 1; }
    argv[0] = self;
    if (argc > 1) return run(argc, argv);
    char *start[] = {self, "-m", PACKAGE, NULL};
    return run(3, start);
}
#endif
