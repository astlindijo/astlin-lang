#include <unistd.h>

/* Publish a complete private snapshot in the same directory. */
static bool ast_atomic_write(const char *path, const char *text, int line) {
    if (!*path || strlen(text) >= AST_DATA_LIMIT) return false;
    size_t size = ast_size_add(strlen(path), sizeof(".XXXXXX"), line);
    char *temporary = ast_alloc(size, line);
    snprintf(temporary, size, "%s.XXXXXX", path);
    int fd = mkstemp(temporary);
    if (fd < 0) return false;
    size_t remaining = strlen(text);
    while (remaining) {
        ssize_t n = write(fd, text, remaining);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) break;
        remaining -= (size_t)n;
        text += n;
    }
    bool ok = !remaining && fsync(fd) == 0;
    if (close(fd) != 0) ok = false;
    if (ok && rename(temporary, path) == 0) return true;
    unlink(temporary);
    return false;
}

#include <fcntl.h>
/* Missing files are distinct from unreadable, non-regular or malformed files. */
static AstJson *ast_read_snapshot(const char *path, int line) {
    int fd = open(path, O_RDONLY | O_NONBLOCK | O_NOFOLLOW);
    if (fd < 0) return errno == ENOENT ? ast_json_bool(false) : ast_json_null();
    struct stat info;
    if (fstat(fd, &info) || !S_ISREG(info.st_mode) || info.st_size <= 0 ||
        (uintmax_t)info.st_size >= AST_DATA_LIMIT) {
        close(fd);
        return ast_json_null();
    }
    size_t length = (size_t)info.st_size;
    char *data = ast_alloc(length + 1, line);
    size_t used = 0;
    while (used <= length) {
        ssize_t n = read(fd, data + used, length + 1 - used);
        if (n < 0 && errno == EINTR) continue;
        if (n < 0) { close(fd); return ast_json_null(); }
        if (!n) break;
        used += (size_t)n;
    }
    close(fd);
    if (used != length || !ast_valid_utf8((const unsigned char *)data, used)) return ast_json_null();
    data[length] = 0;
    AstJson *value = ast_json_try_parse(data, line);
    return value->kind == AST_JOBJECT ? value : ast_json_null();
}
