/*
 * Interactive Terminal runner inside XGB430v Bridge.app/Contents/MacOS/.
 *
 * Ensures a writable working directory ($HOME) so router backups can be saved
 * cleanly, runs the bundled xgb430v-bridge TUI, and pauses on exit so the
 * Terminal window stays readable on completion or error.
 */

#include <libgen.h>
#include <limits.h>
#include <mach-o/dyld.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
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

int main(void) {
    char exe_dir[PATH_MAX];
    if (get_exe_dir(exe_dir, sizeof(exe_dir)) != 0) {
        fprintf(stderr, "Failed to resolve runner path.\n");
        return 1;
    }

    char cli_path[PATH_MAX];
    if (snprintf(cli_path, sizeof(cli_path), "%s/../Resources/cli/xgb430v-bridge", exe_dir) >= (int)sizeof(cli_path)) {
        fprintf(stderr, "CLI path too long.\n");
        return 1;
    }

    /* Finder launches apps with cwd=/ (read-only); switch to $HOME if cwd isn't writable. */
    if (access(".", W_OK) != 0) {
        const char *home = getenv("HOME");
        if (home && home[0] != '\0') {
            (void)chdir(home);
        }
    }

    pid_t pid = fork();
    if (pid < 0) {
        perror("fork");
        return 1;
    }
    if (pid == 0) {
        char *child_argv[] = { cli_path, NULL };
        execv(cli_path, child_argv);
        perror("execv(xgb430v-bridge)");
        _exit(127);
    }

    int status = 0;
    while (waitpid(pid, &status, 0) < 0) {
        /* retry on EINTR */
    }

    int rc = 0;
    if (WIFEXITED(status)) {
        rc = WEXITSTATUS(status);
    } else if (WIFSIGNALED(status)) {
        rc = 128 + WTERMSIG(status);
    }

    printf("\nPress Enter to close this window...");
    fflush(stdout);
    (void)getchar();
    return rc;
}
