/* Optional trusted script bridge. No Python headers, dynamic linking or shell. */
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <spawn.h>
#include <sys/wait.h>
#include <unistd.h>

#define AST_PYTHON_LIMIT (1024u * 1024u)

static AstJson *ast_python_result(AstJson *value, const char *error, int line) {
    AstJson *result = ast_json_set(ast_json_object(), "value", value ? value : ast_json_null(), line);
    return ast_json_set(result, "error", ast_json_string(error), line);
}

static int64_t ast_python_now(void) {
    struct timespec time;
    if (clock_gettime(CLOCK_MONOTONIC, &time)) return -1;
    return (int64_t)time.tv_sec * 1000 + time.tv_nsec / 1000000;
}

/* The child gets its own process group for deadline cleanup. Use a seekable
   input stream so writing a request cannot deadlock against a full reply pipe. */
static pid_t ast_python_spawn(const char *interpreter, const char *script, int input, int output[2]) {
    posix_spawn_file_actions_t actions;
    posix_spawnattr_t attributes;
    if (posix_spawnattr_init(&attributes)) return -1;
    pid_t child = -1;
    if (!posix_spawn_file_actions_init(&actions)) {
        if (!posix_spawnattr_setflags(&attributes, POSIX_SPAWN_SETPGROUP) &&
            !posix_spawnattr_setpgroup(&attributes, 0) &&
            !posix_spawn_file_actions_adddup2(&actions, input, STDIN_FILENO) &&
            !posix_spawn_file_actions_adddup2(&actions, output[1], STDOUT_FILENO) &&
            !posix_spawn_file_actions_addopen(&actions, STDERR_FILENO, "/dev/null", O_WRONLY, 0) &&
            !posix_spawn_file_actions_addclose(&actions, input) &&
            !posix_spawn_file_actions_addclose(&actions, output[0]) &&
            !posix_spawn_file_actions_addclose(&actions, output[1])) {
            char *args[] = {(char *)interpreter, "-I", "-X", "utf8", (char *)script, NULL};
            char *env[] = {"PATH=/usr/bin:/bin", NULL};
            if (posix_spawn(&child, interpreter, &actions, &attributes, args, env)) child = -1;
        }
        posix_spawn_file_actions_destroy(&actions);
    }
    posix_spawnattr_destroy(&attributes);
    return child;
}

static const char *ast_python_collect(pid_t child, int fd, int64_t deadline, char *out, size_t *length) {
    bool eof = false;
    const char *error = "Python process communication failed";
    for (;;) {
        int64_t now = ast_python_now();
        if (now < 0) break;
        if (now >= deadline) { error = "Python script timed out"; break; }
        int remaining = (int)(deadline - now);
        if (eof) {
            int status;
            pid_t result = waitpid(child, &status, WNOHANG);
            if (result == child) {
                return WIFEXITED(status) && !WEXITSTATUS(status) ? NULL : "Python script failed";
            }
            if (result < 0 && errno != EINTR) return "Python process unavailable";
            poll(NULL, 0, remaining < 5 ? remaining : 5);
            continue;
        }
        struct pollfd watcher = {fd, POLLIN, 0};
        int ready = poll(&watcher, 1, remaining);
        if (ready < 0 && errno != EINTR) break;
        if (ready <= 0) continue;
        ssize_t count = read(fd, out + *length, AST_PYTHON_LIMIT + 1 - *length);
        if (count < 0) {
            if (errno == EINTR || errno == EAGAIN) continue;
            break;
        }
        if (!count) eof = true;
        *length += (size_t)count;
        if (*length > AST_PYTHON_LIMIT) { error = "Python output exceeds 1 MiB"; break; }
    }
    kill(-child, SIGKILL);
    kill(child, SIGKILL);
    while (waitpid(child, NULL, 0) < 0 && errno == EINTR) {}
    return error;
}

static AstJson *ast_python_run(const char *interpreter, const char *script, AstJson *payload,
                               int64_t timeout_ms, int line) {
    if (*interpreter != '/' || *script != '/')
        return ast_python_result(NULL, "Python paths must be absolute", line);
    if (timeout_ms < 1 || timeout_ms > 300000)
        return ast_python_result(NULL, "Python timeout must be 1..300000 milliseconds", line);
    const char *input = ast_json_dump(payload, line);
    size_t size = strlen(input);
    if (size > AST_PYTHON_LIMIT) return ast_python_result(NULL, "Python input exceeds 1 MiB", line);

    FILE *stream = tmpfile();
    int output[2];
    if (!stream || fileno(stream) <= STDERR_FILENO || fwrite(input, 1, size, stream) != size ||
        fflush(stream) || fseek(stream, 0, SEEK_SET) || pipe(output)) {
        if (stream) fclose(stream);
        return ast_python_result(NULL, "Python stream setup failed", line);
    }
    char *text = malloc(AST_PYTHON_LIMIT + 1);
    int64_t start = ast_python_now();
    pid_t child = text && start >= 0 ? ast_python_spawn(interpreter, script, fileno(stream), output) : -1;
    fclose(stream);
    close(output[1]);
    size_t length = 0;
    const char *error = child < 0 ? "Could not start Python" :
        ast_python_collect(child, output[0], start + timeout_ms, text, &length);
    close(output[0]);

    AstJson *value = NULL;
    if (!error) {
        text[length] = 0;
        const char *detail = NULL;
        if (ast_valid_utf8((const unsigned char *)text, length))
            value = ast_json_parse_internal(text, line, &detail);
        if (!value) error = "Python script must emit one UTF-8 JSON value";
    }
    free(text);
    return ast_python_result(value, error ? error : "", line);
}
