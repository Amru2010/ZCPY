#include <sys/socket.h>
#include <netinet/in.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <endian.h>
#include <sys/types.h>

#include "protocol.h"

#define PORT 3500

extern long stream_file_to_socket(int out_fd, int in_fd, long total_size);

int hex_to_int(char c)
{
    if (c >= '0' && c <= '9')
        return c - '0';
    if (c >= 'a' && c <= 'f')
        return c - 'a' + 10;
    if (c >= 'A' && c <= 'F')
        return c - 'A' + 10;
    return 0;
}

void generate_fingerprint(uint8_t *uuid_out)
{
    int fd = open("/etc/machine-id", O_RDONLY);
    char hex_id[33] = {0};

    if (fd >= 0)
    {
        if (read(fd, hex_id, 32) < 32) {
            fd = -1; 
        } else {
            close(fd);
        }
    }
    else
    {
        memcpy(hex_id, "00000000000000000000000000000000", 32);
    }

    for (int i = 0; i < 16; i++)
    {
        uuid_out[i] = (hex_to_int(hex_id[i * 2]) << 4) | hex_to_int(hex_id[i * 2 + 1]);
    }

    uid_t uid = getuid();
    *(uint32_t *)uuid_out ^= uid;
}

int main(int argc, char *argv[])
{
    if (argc != 2)
    {
        fprintf(stderr, "Usage: %s <file_to_send>\n", argv[0]);
        return 1;
    }

    /* ---- Open file to send ---- */
    const char *path = argv[1];
    int file_fd = open(path, O_RDONLY);
    if (file_fd < 0)
    {
        perror("open input file");
        return 1;
    }

    struct stat st;
    if (fstat(file_fd, &st) < 0)
    {
        perror("fstat");
        close(file_fd);
        return 1;
    }
    uint64_t file_size = (uint64_t)st.st_size;

    int sfd = socket(AF_INET, SOCK_STREAM, 0);
    if (sfd < 0)
    {
        perror("socket");
        return 1;
    }

    struct sockaddr_in addr = {
        .sin_family = AF_INET,
        .sin_port = htons(PORT),
        .sin_addr.s_addr = INADDR_ANY};

    int opt = 1;
    setsockopt(sfd, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));

    if (bind(sfd, (struct sockaddr *)&addr, sizeof(addr)) < 0)
    {
        perror("bind");
        close(sfd);
        return 1;
    }

    if (listen(sfd, 5) < 0)
    {
        perror("listen");
        close(sfd);
        return 1;
    }

    printf("Server: Waiting for client on port %d...\n", PORT);

    int cfd = accept(sfd, NULL, NULL);
    if (cfd < 0)
    {
        perror("accept");
        close(sfd);
        return 1;
    }

    struct timeval tv;
    tv.tv_sec = 5; // 5 Second Timeout
    tv.tv_usec = 0;
    if (setsockopt(cfd, SOL_SOCKET, SO_RCVTIMEO, (const char *)&tv, sizeof tv) < 0)
    {
        perror("setsockopt timeout");
        close(cfd);
        close(sfd);
        return 1;
    }

    /* ---- Build Protocol Header ---- */
    Header hdr = {0};
    hdr.magic = htobe32(0x5A435059);
    hdr.file_size = htobe64(file_size);
    hdr.last_mod = htobe64((uint64_t)st.st_mtime);

    const char *base_name = strrchr(path, '/');
    if (base_name)
        base_name++;
    else
        base_name = path;

    uint16_t name_len = strlen(base_name);
    if (name_len > 64)
        name_len = 64;
    hdr.name_len = htobe16(name_len);
    memcpy(hdr.filename, base_name, name_len);

    generate_fingerprint(hdr.uuid);

    /* ---- Send Header ---- */
    if (write(cfd, &hdr, sizeof(Header)) != sizeof(Header))
    {
        perror("write header");
        close(file_fd);
        close(cfd);
        close(sfd);
        return 1;
    }

    /* ---- Receive ACK with offset (right now it is 0 only) ---- */
    uint64_t raw_offset;
    if (read(cfd, &raw_offset, sizeof(raw_offset)) != sizeof(raw_offset))
    {
        perror("read ACK (Timeout or Error)");
        close(file_fd);
        close(cfd);
        close(sfd);
        return 1;
    }

    uint64_t offset = be64toh(raw_offset);
    if (offset > 0)
    {
        lseek(file_fd, offset, SEEK_SET);
    }

    printf("Server: Sending %lu bytes...\n", file_size - offset);
    stream_file_to_socket(cfd, file_fd, file_size - offset);

    close(file_fd);
    close(cfd);
    close(sfd);
    return 0;
}