/* Fixed public fixture launcher: no arbitrary command or script argument.
 * Linux clone3 creates the child inside the prepared cgroup before exec.
 * Trusted operator only; not a privilege boundary. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/sched.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>

int main(int argc, char **argv) {
    int binary = argc == 6 && !strcmp(argv[2], "binary-gateway");
    int gateway = argc == 6 && (!strcmp(argv[2], "gateway") || binary);
    if (!gateway && (argc != 3 || (strcmp(argv[2], "reference") && strcmp(argv[2], "zero") &&
                      strcmp(argv[2], "stall")))) return 2;
    int fd = open(argv[1], O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) { perror("open group"); return 2; }
    struct clone_args args = {0};
    args.flags = CLONE_INTO_CGROUP;
    args.exit_signal = SIGCHLD;
    args.cgroup = (uint64_t)fd;
    long pid = syscall(SYS_clone3, &args, sizeof(args));
    if (pid < 0) { perror("clone3 into cgroup"); close(fd); return 2; }
    if (pid == 0) {
        close(fd);
        /* Only a fixed trusted script, relative to the operator's workspace.
         * No agent-supplied executable or environment data. */
        char *const av[] = {"/usr/bin/python3", "-I", "scripts/born_client_policy.py", argv[2], NULL};
        char *const env[] = {"PATH=/usr/bin:/bin", "LANG=C.UTF-8", NULL};
        if (gateway) {
            /* Operator-supplied trusted evaluator, plan and output only.
             * Fixed gateway script; its evaluator inherits this cgroup. */
            char *const gv[] = {"/usr/bin/python3", binary ? "scripts/binary_gateway.py" : "scripts/client_gateway.py",
                                argv[3], argv[4], argv[5], NULL};
            execve(gv[0], gv, env);
        } else {
            execve(av[0], av, env);
        }
        _exit(126);
    }
    close(fd);
    int status;
    while (waitpid((pid_t)pid, &status, 0) < 0) {
        if (errno != EINTR) { perror("waitpid"); return 2; }
    }
    if (WIFEXITED(status)) return WEXITSTATUS(status);
    if (WIFSIGNALED(status)) return 128 + WTERMSIG(status);
    return 2;
}
