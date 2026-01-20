#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
#include <endian.h>

#include "protocol.h"

#define PORT 3500

extern long stream_socket_to_file(int out_fd, int in_fd, long total_size);

void sanitize_filename(char *dst, const char *src)
{
    const char *base = strrchr(src, '/');
    if (base) {
        strcpy(dst, base + 1);
    } else {
        strcpy(dst, src);
    }
}

int main(void)
{
    int sfd = socket(AF_INET, SOCK_STREAM, 0);
    if (sfd < 0) { perror("socket"); return 1; }

    struct sockaddr_in addr = { .sin_family = AF_INET, .sin_port = htons(PORT) };
    inet_pton(AF_INET, "127.0.0.1", &addr.sin_addr);

    if (connect(sfd, (struct sockaddr *)&addr, sizeof(addr)) < 0) {
        perror("connect");
        close(sfd);
        return 1;
    }

    /* ---- Receive Protocol Header ---- */
    Header hdr;
    if (read(sfd, &hdr, sizeof(Header)) != sizeof(Header)) {
        perror("read header");
        close(sfd); 
        return 1;
    }

    if (be32toh(hdr.magic) != 0x5A435059) {
        fprintf(stderr, "Invalid protocol magic\n");
        close(sfd); 
        return 1;
    }

    uint64_t file_size = be64toh(hdr.file_size);
    uint16_t name_len = be16toh(hdr.name_len);

    if (name_len > 64) {
        fprintf(stderr, "Invalid filename length\n");
        close(sfd);
        return 1;
    }

    // SANITIZE the filename to avoid ../../ type of attacks get the basename
    char filename[65] = {0};
    sanitize_filename(filename, hdr.filename);

    printf("Incoming file: %s (%lu bytes)\n", filename, (unsigned long)file_size);

    int out_fd = open(filename, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (out_fd < 0) {
        perror("open output file");
        close(sfd);
        return 1;
    }

    /* ---- Send ACK ---- */
    uint64_t offset = 0;
    uint64_t net_offset = htobe64(offset);

    if (write(sfd, &net_offset, sizeof(net_offset)) != sizeof(net_offset)) {
        perror("write ACK");
        close(out_fd); 
        close(sfd);
        return 1;
    }

    /* ---- Zero-Copy Transfer ---- */
    long received_bytes = stream_socket_to_file(out_fd, sfd, file_size);

    if (received_bytes == (long)file_size) {
        printf("Client: File received successfully (%ld bytes).\n", received_bytes);
    } else {
        fprintf(stderr, "Client: Incomplete (%ld / %lu bytes).\n", received_bytes, file_size);
    }

    close(out_fd);
    close(sfd);
    return 0;
}