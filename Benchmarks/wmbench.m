// wmbench: watches windows from outside any window manager and says when they changed.
//
// It asks WindowServer, about once a millisecond, where a set of windows is and whether they are on screen,
// and which process is frontmost. It can start a command or post a key press first, and then reports every
// change with the time since that trigger. The window manager under test is never asked anything, so the
// same measurement applies to all of them.
//
//     wmbench windows <pid>...            one line per ordinary window: id pid onscreen x y w h
//     wmbench front                       the frontmost process
//     wmbench watch --wids 1,2,3 [--timeout ms] [--settle ms] [--front]
//                   [--key <keycode>[:alt][:shift][:ctrl][:cmd]] [--exec <command> <argument>...]
//
// `watch` prints one JSON object: the display, the first state, and the changes in order. It stops once
// nothing has changed for `--settle` milliseconds after the first change (and the command has exited), or
// at `--timeout` when nothing changed at all.
//
// Build: clang -O2 -fobjc-arc -o wmbench wmbench.m -framework ApplicationServices -framework Foundation \
//            -F/System/Library/PrivateFrameworks -framework SkyLight

#import <ApplicationServices/ApplicationServices.h>
#import <Foundation/Foundation.h>
#include <mach/mach_time.h>
#include <spawn.h>
#include <sys/wait.h>

extern char** environ;
extern OSStatus _SLPSGetFrontProcess(ProcessSerialNumber* psn);

#define MAX_WINDOWS 64

typedef struct {
    uint32_t wid;
    bool exists, on;
    int x, y, w, h;
} window_t;

static double now_ms(void) {
    static mach_timebase_info_data_t timebase;
    if (!timebase.denom) mach_timebase_info(&timebase);
    return mach_absolute_time() * (double)timebase.numer / timebase.denom / 1e6;
}

#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
static pid_t front_pid(void) {
    ProcessSerialNumber psn;
    pid_t pid = 0;
    if (_SLPSGetFrontProcess(&psn) != noErr || GetProcessPID(&psn, &pid) != noErr) return 0;
    return pid;
}
#pragma clang diagnostic pop

static void read_windows(CFArrayRef ids, window_t* windows, int count) {
    for (int i = 0; i < count; i++) windows[i].exists = windows[i].on = false;
    CFArrayRef list = CGWindowListCreateDescriptionFromArray(ids);
    if (!list) return;
    for (CFIndex k = 0; k < CFArrayGetCount(list); k++) {
        CFDictionaryRef info = CFArrayGetValueAtIndex(list, k);
        int number = 0;
        CFNumberRef value = CFDictionaryGetValue(info, kCGWindowNumber);
        if (!value || !CFNumberGetValue(value, kCFNumberIntType, &number)) continue;
        for (int i = 0; i < count; i++) {
            if (windows[i].wid != (uint32_t)number) continue;
            CGRect bounds = CGRectZero;
            CFDictionaryRef rect = CFDictionaryGetValue(info, kCGWindowBounds);
            if (rect) CGRectMakeWithDictionaryRepresentation(rect, &bounds);
            CFBooleanRef on = CFDictionaryGetValue(info, kCGWindowIsOnscreen);
            windows[i].exists = true;
            windows[i].on = on && CFBooleanGetValue(on);
            windows[i].x = (int)lround(bounds.origin.x);
            windows[i].y = (int)lround(bounds.origin.y);
            windows[i].w = (int)lround(bounds.size.width);
            windows[i].h = (int)lround(bounds.size.height);
        }
    }
    CFRelease(list);
}

static bool same(const window_t* a, const window_t* b) {
    return a->exists == b->exists && a->on == b->on && a->x == b->x && a->y == b->y && a->w == b->w && a->h == b->h;
}

static void print_window(const window_t* w) {
    printf("\"wid\":%u,\"exists\":%s,\"on\":%s,\"x\":%d,\"y\":%d,\"w\":%d,\"h\":%d", w->wid,
           w->exists ? "true" : "false", w->on ? "true" : "false", w->x, w->y, w->w, w->h);
}

static int list_windows(int argc, char** argv) {
    CFArrayRef list = CGWindowListCopyWindowInfo(kCGWindowListOptionAll, kCGNullWindowID);
    if (!list) return 1;
    for (CFIndex k = 0; k < CFArrayGetCount(list); k++) {
        CFDictionaryRef info = CFArrayGetValueAtIndex(list, k);
        int number = 0, pid = 0, layer = 0;
        CFNumberGetValue(CFDictionaryGetValue(info, kCGWindowNumber), kCFNumberIntType, &number);
        CFNumberGetValue(CFDictionaryGetValue(info, kCGWindowOwnerPID), kCFNumberIntType, &pid);
        CFNumberGetValue(CFDictionaryGetValue(info, kCGWindowLayer), kCFNumberIntType, &layer);
        if (layer != 0) continue;
        bool wanted = false;
        for (int i = 0; i < argc; i++) if (atoi(argv[i]) == pid) wanted = true;
        if (!wanted) continue;
        CGRect bounds = CGRectZero;
        CFDictionaryRef rect = CFDictionaryGetValue(info, kCGWindowBounds);
        if (rect) CGRectMakeWithDictionaryRepresentation(rect, &bounds);
        CFBooleanRef on = CFDictionaryGetValue(info, kCGWindowIsOnscreen);
        printf("%d %d %d %d %d %d %d\n", number, pid, on && CFBooleanGetValue(on) ? 1 : 0, (int)lround(bounds.origin.x),
               (int)lround(bounds.origin.y), (int)lround(bounds.size.width), (int)lround(bounds.size.height));
    }
    CFRelease(list);
    return 0;
}

static int watch(int argc, char** argv) {
    window_t now[MAX_WINDOWS], before[MAX_WINDOWS];
    int count = 0;
    double timeout = 3000, settle = 150;
    bool watch_front = false;
    int key = -1;
    CGEventFlags flags = 0;
    char** command = NULL;

    for (int i = 0; i < argc; i++) {
        const char* a = argv[i];
        if (strcmp(a, "--wids") == 0 && i + 1 < argc) {
            char* list = strdup(argv[++i]);
            for (char* token = strtok(list, ","); token && count < MAX_WINDOWS; token = strtok(NULL, ","))
                now[count++] = (window_t){ .wid = (uint32_t)strtoul(token, NULL, 10) };
            free(list);
        } else if (strcmp(a, "--timeout") == 0 && i + 1 < argc) {
            timeout = atof(argv[++i]);
        } else if (strcmp(a, "--settle") == 0 && i + 1 < argc) {
            settle = atof(argv[++i]);
        } else if (strcmp(a, "--front") == 0) {
            watch_front = true;
        } else if (strcmp(a, "--key") == 0 && i + 1 < argc) {
            char* spec = strdup(argv[++i]);
            char* token = strtok(spec, ":");
            key = atoi(token);
            while ((token = strtok(NULL, ":"))) {
                if (strcmp(token, "alt") == 0) flags |= kCGEventFlagMaskAlternate;
                else if (strcmp(token, "shift") == 0) flags |= kCGEventFlagMaskShift;
                else if (strcmp(token, "ctrl") == 0) flags |= kCGEventFlagMaskControl;
                else if (strcmp(token, "cmd") == 0) flags |= kCGEventFlagMaskCommand;
            }
            free(spec);
        } else if (strcmp(a, "--exec") == 0 && i + 1 < argc) {
            command = &argv[i + 1];
            break;
        } else {
            fprintf(stderr, "wmbench watch: unknown argument %s\n", a);
            return 2;
        }
    }
    if (count == 0 && !watch_front) {
        fprintf(stderr, "wmbench watch: nothing to watch\n");
        return 2;
    }

    const void* raw[MAX_WINDOWS];
    for (int i = 0; i < count; i++) raw[i] = (const void*)(uintptr_t)now[i].wid;
    CFArrayRef ids = CFArrayCreate(NULL, raw, count, NULL);

    read_windows(ids, now, count);
    pid_t front = watch_front ? front_pid() : 0;
    CGRect display = CGDisplayBounds(CGMainDisplayID());
    printf("{\"display\":[%d,%d,%d,%d],\"front\":%d,\"first\":[", (int)display.origin.x, (int)display.origin.y,
           (int)display.size.width, (int)display.size.height, front);
    for (int i = 0; i < count; i++) {
        printf("%s{", i ? "," : "");
        print_window(&now[i]);
        printf("}");
    }
    printf("],\"changes\":[");

    pid_t child = 0;
    double exited = -1;
    CGEventSourceRef source = NULL;
    bool key_is_down = false;
    double start = now_ms();
    if (key >= 0) {
        source = CGEventSourceCreate(kCGEventSourceStateHIDSystemState);
        // The first event a process posts takes 20 to 40 ms to leave, later ones a third of a millisecond.
        // A key nobody binds (F20) goes first, so the measured one is posted the way a held keyboard's is.
        for (int down = 1; down >= 0; down--) {
            CGEventRef warm = CGEventCreateKeyboardEvent(source, 90, down);
            CGEventPost(kCGHIDEventTap, warm);
            CFRelease(warm);
            usleep(60000);
        }
        read_windows(ids, now, count);
        CGEventRef down = CGEventCreateKeyboardEvent(source, (CGKeyCode)key, true);
        CGEventSetFlags(down, flags);
        start = now_ms();
        CGEventPost(kCGHIDEventTap, down);
        CFRelease(down);
        key_is_down = true;
    } else if (command) {
        posix_spawn_file_actions_t actions;
        posix_spawn_file_actions_init(&actions);
        posix_spawn_file_actions_addopen(&actions, 0, "/dev/null", O_RDONLY, 0);
        posix_spawn_file_actions_addopen(&actions, 1, "/dev/null", O_WRONLY, 0);
        posix_spawn_file_actions_addopen(&actions, 2, "/dev/null", O_WRONLY, 0);
        start = now_ms();
        if (posix_spawnp(&child, command[0], &actions, NULL, command, environ) != 0) {
            fprintf(stderr, "wmbench watch: cannot run %s\n", command[0]);
            return 1;
        }
        posix_spawn_file_actions_destroy(&actions);
    }

    double last_change = -1;
    long polls = 0, changes = 0;
    for (;;) {
        double t = now_ms() - start;
        if (key_is_down && t >= 20) {
            CGEventRef up = CGEventCreateKeyboardEvent(source, (CGKeyCode)key, false);
            CGEventSetFlags(up, flags);
            CGEventPost(kCGHIDEventTap, up);
            CFRelease(up);
            key_is_down = false;
        }
        if (child && exited < 0) {
            int status;
            if (waitpid(child, &status, WNOHANG) == child) exited = t;
        }
        memcpy(before, now, sizeof(window_t) * count);
        read_windows(ids, now, count);
        pid_t front_now = watch_front ? front_pid() : 0;
        t = now_ms() - start;
        polls++;
        for (int i = 0; i < count; i++) {
            if (same(&before[i], &now[i])) continue;
            printf("%s{\"t\":%.2f,", changes++ ? "," : "", t);
            print_window(&now[i]);
            printf("}");
            last_change = t;
        }
        if (front_now != front) {
            printf("%s{\"t\":%.2f,\"front\":%d}", changes++ ? "," : "", t, front_now);
            front = front_now;
            last_change = t;
        }
        bool triggered = !key_is_down && (!child || exited >= 0);
        if (last_change >= 0 && triggered && t - last_change >= settle) break;
        if (t >= timeout) break;
        usleep(300);
    }
    if (child && exited < 0) {
        int status;
        waitpid(child, &status, 0);
        exited = now_ms() - start;
    }
    printf("],\"exited\":%.2f,\"polls\":%ld,\"elapsed\":%.2f}\n", exited, polls, now_ms() - start);
    return 0;
}

int main(int argc, char** argv) {
    @autoreleasepool {
        if (argc >= 3 && strcmp(argv[1], "windows") == 0) return list_windows(argc - 2, argv + 2);
        if (argc >= 2 && strcmp(argv[1], "front") == 0) {
            printf("%d\n", front_pid());
            return 0;
        }
        if (argc >= 3 && strcmp(argv[1], "watch") == 0) return watch(argc - 2, argv + 2);
        fprintf(stderr, "usage: wmbench windows <pid>... | front | watch --wids <ids> [--front] [--timeout ms] [--settle ms] "
                        "[--key <code>[:alt][:shift]] [--exec <command>...]\n");
        return 2;
    }
}
