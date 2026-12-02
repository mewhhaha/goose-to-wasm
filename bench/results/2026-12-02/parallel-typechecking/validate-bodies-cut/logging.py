#!/usr/bin/env python3
"""Emit each worker guard diagnostic as a single trace record."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
value = source.read_text()
a = value.index('                fprintf(stderr, "NATIVE_WORKER_DIAGNOSTIC')
b = value.index("                fputc('\\n', stderr);", a) + len("                fputc('\\n', stderr);")
value = value[:a] + r'''                char text[PIPE_BUF];
                int prefix = snprintf(text, sizeof text,
                    "NATIVE_WORKER_DIAGNOSTIC %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " ",
                    cell64(item, 0), cell64(item, 8), cell64(item, 16),
                    cell64(item, 24), cell64(item, 32));
                SPARSE_REQUIRE(prefix >= 0 && (size_t)prefix + 6 < sizeof text);
                size_t used = (size_t)prefix;
                static const char digits[] = "0123456789abcdef";
                size_t count = (size_t)bytes;
                size_t capacity = (sizeof text - used - 4) / 2;
                if (count > capacity) count = capacity;
                for (size_t k = 0; k < count; ++k) {
                    unsigned ch = messages.data[(size_t)addr + k];
                    text[used++] = digits[ch >> 4];
                    text[used++] = digits[ch & 15];
                }
                if (count < (size_t)bytes) {
                    memcpy(text + used, "...", 3);
                    used += 3;
                }
                text[used++] = '\n';
                ssize_t sent;
                do { sent = write(STDERR_FILENO, text, used); } while (sent < 0 && errno == EINTR);
                SPARSE_REQUIRE(sent == (ssize_t)used);''' + value[b:]
output.write_text(value)
