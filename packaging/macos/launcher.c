/*
 * macOS .app bundle launcher for XGB430v Bridge.
 *
 * - Double-clicked in Finder (non-TTY): opens Terminal.app running the
 *   bundled Mach-O TTY wrapper (no AppleScript / Automation permission prompt).
 * - Invoked from an existing terminal (TTY): execs the CLI directly so CLI
 *   subcommands and flags work normally.
 */

#include <libgen.h>
#include <limits.h>
#include <mach-o/dyld.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static int get_exe_dir(char *out, size_t out_size) {
    char raw[PATH_MAX];
    uint32_t size = sizeof(raw);
    if (_NSGetExecutablePath(raw, &size) != 0) {
        return -1;
    }
    char resolved[PATH_MAX];
    if (realpath(raw, resolved) == NULL) {
        strncpy(resolved, raw, sizeof(resolved) - 1);
        resolved[sizeof(resolved) - 1] = '\0';
    }
    char *dir = dirname(resolved);
    if (snprintf(out, out_size, "%s", dir) >= (int)out_size) {
        return -1;
    }
    return 0;
}

int main(int argc, char *argv[]) {
    char exe_dir[PATH_MAX];
    if (get_exe_dir(exe_dir, sizeof(exe_dir)) != 0) {
        fprintf(stderr, "Failed to resolve application path.\n");
        return 1;
    }

    if (isatty(STDIN_FILENO)) {
        char cli_path[PATH_MAX];
        if (snprintf(cli_path, sizeof(cli_path), "%s/../Resources/cli/xgb430v-bridge", exe_dir) >= (int)sizeof(cli_path)) {
            fprintf(stderr, "CLI path too long.\n");
            return 1;
        }
        argv[0] = cli_path;
        execv(cli_path, argv);
        perror("execv(xgb430v-bridge)");
        return 1;
    }

    char runner_path[PATH_MAX];
    if (snprintf(runner_path, sizeof(runner_path), "%s/xgb430v-bridge-tty", exe_dir) >= (int)sizeof(runner_path)) {
        fprintf(stderr, "Runner path too long.\n");
        return 1;
    }

    char *open_argv[] = {
        "/usr/bin/open",
        "-a",
        "Terminal",
        runner_path,
        NULL,
    };
    execv("/usr/bin/open", open_argv);
    perror("execv(/usr/bin/open)");
    return 1;
}
