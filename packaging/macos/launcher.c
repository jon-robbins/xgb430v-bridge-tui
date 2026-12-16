/*
 * macOS .app bundle launcher for XGB430v Bridge.
 *
 * - Invoked from an existing terminal (TTY): execs the bundled CLI directly so
 *   CLI subcommands and flags work normally.
 * - Double-clicked in Finder / DMG (non-TTY): writes a self-deleting temporary
 *   .command script in $TMPDIR and opens it in Terminal.app via /usr/bin/open.
 *
 * Why a temporary .command instead of `open -a Terminal <inner-binary>`:
 * On macOS Sequoia+, LaunchServices applies a standalone Gatekeeper check to
 * bare Mach-O binaries opened via `open -a Terminal` and rejects inner bundle
 * helpers ("does not seem to be an app") even when the .app is notarized.
 * Opening a locally created .command avoids both that Gatekeeper false-positive
 * and the macOS Automation TCC prompt triggered by AppleScript/osascript.
 */

#include <libgen.h>
#include <limits.h>
#include <mach-o/dyld.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/xattr.h>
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

static void write_shell_single_quoted(FILE *fp, const char *s) {
    fputc('\'', fp);
    for (const char *p = s; *p != '\0'; p++) {
        if (*p == '\'') {
            fputs("'\\''", fp);
        } else {
            fputc(*p, fp);
        }
    }
    fputc('\'', fp);
}

int main(int argc, char *argv[]) {
    char exe_dir[PATH_MAX];
    if (get_exe_dir(exe_dir, sizeof(exe_dir)) != 0) {
        fprintf(stderr, "Failed to resolve application path.\n");
        return 1;
    }

    char cli_path[PATH_MAX];
    if (snprintf(cli_path, sizeof(cli_path), "%s/../Resources/cli/xgb430v-bridge", exe_dir) >= (int)sizeof(cli_path)) {
        fprintf(stderr, "CLI path too long.\n");
        return 1;
    }

    if (isatty(STDIN_FILENO)) {
        argv[0] = cli_path;
        execv(cli_path, argv);
        perror("execv(xgb430v-bridge)");
        return 1;
    }

    const char *tmpdir = getenv("TMPDIR");
    if (tmpdir == NULL || tmpdir[0] == '\0') {
        tmpdir = "/tmp";
    }

    char script_path[PATH_MAX];
    size_t tlen = strlen(tmpdir);
    const char *sep = (tlen > 0 && tmpdir[tlen - 1] == '/') ? "" : "/";
    if (snprintf(script_path, sizeof(script_path), "%s%sxgb430v-bridge-XXXXXX.command", tmpdir, sep) >= (int)sizeof(script_path)) {
        fprintf(stderr, "Temporary script path too long.\n");
        return 1;
    }

    int fd = mkstemps(script_path, 8); /* 8 == strlen(".command") */
    if (fd < 0) {
        perror("mkstemps");
        return 1;
    }

    if (fchmod(fd, 0700) != 0) {
        perror("fchmod");
        close(fd);
        unlink(script_path);
        return 1;
    }

    FILE *fp = fdopen(fd, "w");
    if (fp == NULL) {
        perror("fdopen");
        close(fd);
        unlink(script_path);
        return 1;
    }

    fputs("#!/bin/bash\n", fp);
    fputs("rm -f -- \"$0\"\n", fp);
    fputs("[ -w \".\" ] || cd \"$HOME\"\n", fp);
    write_shell_single_quoted(fp, cli_path);
    fputs("\nSTATUS=$?\n", fp);
    fputs("echo \"\"\n", fp);
    fputs("read -r -p \"Press Enter to close this window...\"\n", fp);
    fputs("exit \"$STATUS\"\n", fp);

    if (fclose(fp) != 0) {
        perror("fclose");
        unlink(script_path);
        return 1;
    }

    /* Ensure the temp helper carries no quarantine attribute. */
    (void)removexattr(script_path, "com.apple.quarantine", 0);

    char *open_argv[] = {
        "/usr/bin/open",
        "-a",
        "Terminal",
        script_path,
        NULL,
    };
    execv("/usr/bin/open", open_argv);
    perror("execv(/usr/bin/open)");
    unlink(script_path);
    return 1;
}
