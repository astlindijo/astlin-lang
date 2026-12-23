/* One cooperative event loop per native process. Only the application thread
   touches libcurl or the collector. Handles remain valid across gc_collect. */
#define AST_HTTP_SLOTS 16
static AstHttpJob ast_jobs[AST_HTTP_SLOTS];
static CURLM *ast_multi;
static int64_t ast_job_id;

static AstHttpJob *ast_http_find(int64_t id) {
    for (int i = 0; i < AST_HTTP_SLOTS; ++i)
        if (id > 0 && ast_jobs[i].id == id) return &ast_jobs[i];
    return NULL;
}
static bool ast_http_cancel(int64_t id) {
    AstHttpJob *job = ast_http_find(id);
    if (!job) return false;
    curl_multi_remove_handle(ast_multi, job->handle);
    curl_easy_cleanup(job->handle);
    curl_slist_free_all(job->headers);
    free(job->output.data);
    *job = (AstHttpJob){0};
    return true;
}
static void ast_http_close_all(void) {
    for (int i = 0; i < AST_HTTP_SLOTS; ++i) ast_http_cancel(ast_jobs[i].id);
    curl_multi_cleanup(ast_multi);
}
static int64_t ast_http_begin(const char *url, AstJson *headers, const char *body,
                              int64_t timeout, bool stream, int line) {
    AstHttpJob *job = NULL;
    for (int i = 0; i < AST_HTTP_SLOTS; ++i)
        if (!ast_jobs[i].id) { job = &ast_jobs[i]; break; }
    if (!job || ast_job_id == INT64_MAX) return 0;
    if (ast_http_send("POST", url, headers, body, timeout, NULL, job, line)) return 0;
    if (!ast_multi) {
        ast_multi = curl_multi_init();
        if (!ast_multi || atexit(ast_http_close_all)) ast_fail(line, "HTTP event loop initialization failed");
    }
    job->id = ++ast_job_id;
    job->stream = stream;
    if (curl_multi_add_handle(ast_multi, job->handle) != CURLM_OK) {
        ast_http_cancel(job->id);
        return 0;
    }
    return job->id;
}

static bool ast_http_drive(void) {
    int running, pending;
    if (curl_multi_perform(ast_multi, &running) != CURLM_OK) return false;
    CURLMsg *message;
    while ((message = curl_multi_info_read(ast_multi, &pending))) {
        if (message->msg != CURLMSG_DONE) continue;
        for (int i = 0; i < AST_HTTP_SLOTS; ++i) {
            if (ast_jobs[i].handle == message->easy_handle) {
                ast_jobs[i].complete = true;
                ast_jobs[i].code = message->data.result;
                break;
            }
        }
    }
    return true;
}

/* Scan for a blank line incrementally, then assemble only the data fields.
   A CR at the end of an incoming buffer may be the first half of CRLF. */
static const char *ast_sse_event(AstHttpJob *job, int line) {
    const char *text = job->output.data;
    size_t end = job->output.size;
    while (job->scanned < end) {
        size_t i = job->scanned;
        if (text[i] != '\r' && text[i] != '\n') { ++job->scanned; continue; }
        if (text[i] == '\r' && i + 1 == end && !job->complete) break;
        job->scanned += text[i] == '\r' && i + 1 < end && text[i + 1] == '\n' ? 2 : 1;
        if (i != job->offset && text[i - 1] != '\r' && text[i - 1] != '\n') continue;
        size_t start = job->offset;
        job->offset = job->scanned;
        if (start == i) continue;
        if (!ast_valid_utf8((const unsigned char *)text + start, i - start)) return "";
        AstBuffer data = ast_buffer(line);
        if (!start && i >= 3 && !memcmp(text, "\xef\xbb\xbf", 3)) start += 3;
        bool found = false;
        while (start < i) {
            size_t stop = start;
            while (stop < i && text[stop] != '\n' && text[stop] != '\r') ++stop;
            if (stop - start >= 5 && !memcmp(text + start, "data:", 5)) {
                start += 5;
                if (start < stop && text[start] == ' ') ++start;
                if (found) ast_buffer_char(&data, '\n');
                ast_buffer_write(&data, text + start, stop - start);
                found = true;
            }
            start = stop + 1;
        }
        if (data.len) return data.data;
    }
    return NULL;
}

static AstJson *ast_http_poll(int64_t id, int64_t wait_ms, int line) {
    AstHttpJob *job = ast_http_find(id);
    if (!job) return ast_http_response(0, "", "Unknown or closed HTTP request", line);
    if (wait_ms < 0 || wait_ms > 1000) ast_fail(line, "Poll interval must be 0..1000 milliseconds");
    const char *error = "HTTP event loop failed", *body = "";
    long status = 0;
    for (;;) {
        if (!ast_http_drive()) break;
        curl_easy_getinfo(job->handle, CURLINFO_RESPONSE_CODE, &status);
        if (job->complete && job->code != CURLE_OK) {
            error = job->output.too_large ? "HTTP response exceeds 32 MiB" : curl_easy_strerror(job->code);
            break;
        }
        if (job->stream && status >= 200 && status < 300) {
            const char *event = ast_sse_event(job, line);
            if (event && *event) return ast_http_response(status, event, "", line);
            if (event || job->complete) { error = "Invalid or incomplete event stream"; break; }
        }
        if (job->complete) {
            if (!ast_valid_utf8((const unsigned char *)job->output.data, job->output.size)) {
                error = "HTTP response is not valid UTF-8 text";
            } else {
                error = "";
                if (!job->stream) body = ast_copy_text(job->output.data, job->output.size, line);
            }
            break;
        }
        if (!wait_ms) return ast_http_response(0, "", "", line);
        int ready;
        if (curl_multi_poll(ast_multi, NULL, 0, (int)wait_ms, &ready) != CURLM_OK) break;
        wait_ms = 0;
    }
    ast_http_cancel(id);
    return ast_http_response(status, body, error, line);
}
