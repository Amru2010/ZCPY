#define _GNU_SOURCE

#include <stdio.h>
#include <unistd.h>
#include <errno.h>
#include <fcntl.h>

#define PIPE_CHUNK_SIZE (1024 * 1024) // 1 MB

// External Assembly Link
extern long asm_receivefile(int fd_in, long *off_in, int fd_out, long *off_out, size_t len, unsigned int flags);

long stream_socket_to_file(int out_fd, int in_fd, long total_size)
{
    int pipefd[2];
    long total_received = 0;

    if (pipe(pipefd) == -1)
    {
        perror("pipe creation failed");
        return -1;
    }
    if (fcntl(pipefd[0], F_SETPIPE_SZ, 1048576) == -1) // Request 1MB pipe buffer
    {
        perror("fcntl F_SETPIPE_SZ failed");
        // Not fatal just limit couldn't be increased
    }
    int pipe_read_end = pipefd[0];
    int pipe_write_end = pipefd[1];

    while (total_received < total_size)
    {
        long remaining = total_size - total_received;
        size_t chunk_len = (remaining < PIPE_CHUNK_SIZE) ? remaining : PIPE_CHUNK_SIZE;

        long spliced_in = asm_receivefile(in_fd, NULL, pipe_write_end, NULL, chunk_len, 0);

        if (spliced_in <= 0)
        {
            if (spliced_in < 0)
            {
                errno = -spliced_in;
                if (errno == EINTR || errno == EAGAIN)
                {
                    usleep(1000);
                    continue;
                }
                perror("splice in failed");
            }
            break;
        }

        long spliced_out = asm_receivefile(pipe_read_end, NULL, out_fd, NULL, spliced_in, 0);

        if (spliced_out <= 0)
        {
            if (spliced_out < 0)
            {
                errno = -spliced_out;
                perror("splice out failed");
            }
            break;
        }

        total_received += spliced_out;
        // printf("[DEBUG] Chunk Received: %ld | Total: %ld/%ld\n", spliced_out, total_received, total_size);
    }
    printf("[DEBUG] Total: %ld/%ld\n", total_received, total_size);
    close(pipe_read_end);
    close(pipe_write_end);

    if (total_received != total_size)
    {
        fprintf(stderr, "Warning: Expected %ld bytes, but received %ld.\n", total_size, total_received);
    }

    return total_received;
}
