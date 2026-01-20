#include <stdio.h>
#include <unistd.h>
#include <errno.h>

#define BYTES_PER_CHUNK (64 * 1024 * 1024)

// External Assembly Link
extern long asm_sendfile(int out_fd, int in_fd, long *offset, long count);

long stream_file_to_socket(int out_fd, int in_fd, long total_size)
{
    long offset = 0;
    long total_sent = 0;

    while (total_sent < total_size)
    {
        long remaining = total_size - total_sent;
        long chunk = (remaining < BYTES_PER_CHUNK) ? remaining : BYTES_PER_CHUNK;

        long sent = asm_sendfile(out_fd, in_fd, &offset, chunk);

        if (sent < 0)
        {
            long err_code = -sent; // Convert -11 to 11 (EAGAIN)

            if (err_code == EINTR)
                continue;
            if (err_code == EAGAIN)
            {
                usleep(1000);
                continue;
            }

            // Set C errno manually so perror() works if you use it later
            errno = err_code;
            return -1;
        }
        if (sent == 0)
            break;

        total_sent += sent;
        printf("[DEBUG] Chunk Sent: %ld | Total: %ld/%ld\n", sent, total_sent, total_size);
    }
    return total_sent;
}
