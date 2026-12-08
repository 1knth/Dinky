// spaces: lists a display's desktops and adds or removes one, for benchmark set-up and clean-up.
//
//     spaces list            one line per display: its current Space, then every Space as id:type
//     spaces add             adds a desktop at the end of the main display's Spaces and prints its id
//     spaces remove <id>     removes a desktop; windows on it go to the display's current Space
//     spaces of <window>...  the Space each window is on
//
// Build (from the repository root):
//     clang -O2 -fobjc-arc -I Sources/RingPrivate/include -I Sources/RingPrivate -o Benchmarks/spaces \
//         Benchmarks/spaces.m Sources/RingPrivate/*.m -framework AppKit -framework ApplicationServices

#import <AppKit/AppKit.h>
#import "RingPrivate.h"

int main(int argc, char** argv) {
    @autoreleasepool {
        [NSApplication sharedApplication];
        const char* command = argc >= 2 ? argv[1] : "";
        RNDisplayList displays = { 0 };
        if (rn_copy_displays(&displays) != RNStatusSuccess || displays.count == 0) {
            fprintf(stderr, "spaces: cannot read the displays\n");
            return 1;
        }
        if (strcmp(command, "list") == 0) {
            for (size_t d = 0; d < displays.count; d++) {
                const RNDisplay* display = &displays.displays[d];
                printf("%s current=%llu", display->identifier, display->currentSpaceID);
                for (size_t s = 0; s < display->spaceCount; s++)
                    printf(" %llu:%d", display->spaces[s].spaceID, display->spaces[s].type);
                printf("\n");
            }
            return 0;
        }
        if (strcmp(command, "add") == 0) {
            RNStatus status = RNStatusSuccess;
            uint64_t made = rn_create_space(displays.displays[0].identifier, &status);
            if (!made) {
                fprintf(stderr, "spaces: could not add a desktop (status %d)\n", status);
                return 1;
            }
            printf("%llu\n", made);
            return 0;
        }
        if (strcmp(command, "remove") == 0 && argc >= 3) {
            RNStatus status = rn_destroy_space(strtoull(argv[2], NULL, 10));
            if (status != RNStatusSuccess) {
                fprintf(stderr, "spaces: could not remove the desktop (status %d)\n", status);
                return 1;
            }
            usleep(100000);
            return 0;
        }
        if (strcmp(command, "of") == 0 && argc >= 3) {
            for (int i = 2; i < argc; i++)
                printf("%s %llu\n", argv[i], rn_window_space((uint32_t)strtoul(argv[i], NULL, 10)));
            return 0;
        }
        fprintf(stderr, "usage: spaces list | add | remove <id> | of <window>...\n");
        return 2;
    }
}
