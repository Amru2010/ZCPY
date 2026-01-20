#include <sys/socket.h>
#include <netinet/in.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <endian.h>

#include "protocol.h"

#define PORT 3500

extern long stream_file_to_socket(int out_fd, int in_fd, long total_size);

int main(void)
{
    int sfd = socket(AF_INET, SOCK_STREAM, 0);
    if (sfd < 0) { perror("socket"); return 1; }

    struct sockaddr_in addr = {
        .sin_family = AF_INET,
        .sin_port = htons(PORT),
        .sin_addr.s_addr = INADDR_ANY
    };

    int opt = 1;
    setsockopt(sfd, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));

    if (bind(sfd, (struct sockaddr *)&addr, sizeof(addr)) < 0) {
        perror("bind");
        close(sfd);
        return 1;
    }

    if (listen(sfd, 5) < 0) {
        perror("listen");
        close(sfd);
        return 1;
    }

    printf("Server: Waiting for client on port %d...\n", PORT);

    int cfd = accept(sfd, NULL, NULL);
    if (cfd < 0) {
        perror("accept");
        close(sfd);
        return 1;
    }

    struct timeval tv;
    tv.tv_sec = 5; // 5 Second Timeout
    tv.tv_usec = 0;
    if (setsockopt(cfd, SOL_SOCKET, SO_RCVTIMEO, (const char *)&tv, sizeof tv) < 0) {
        perror("setsockopt timeout");
        close(cfd);
        close(sfd);
        return 1;
    }

    /* ---- Open file to send ---- */
    const char *path = "test_input.txt"; // hardcoded right now will turn to command line argument later
    int file_fd = open(path, O_RDONLY);
    if (file_fd < 0) {
        perror("open input file");
        close(cfd);
        close(sfd);
        return 1;
    }

    struct stat st;
    if (fstat(file_fd, &st) < 0) {
        perror("fstat");
        close(file_fd); close(cfd); close(sfd);
        return 1;
    }
    uint64_t file_size = (uint64_t)st.st_size;

    /* ---- Build Protocol Header ---- */
    Header hdr = {0};
    hdr.magic = htobe32(0x5A435059);
    hdr.file_size = htobe64(file_size);
    hdr.last_mod = htobe64((uint64_t)st.st_mtime);
    
    uint16_t name_len = strlen(path);
    if (name_len > 64) name_len = 64;
    hdr.name_len = htobe16(name_len);
    strncpy(hdr.filename, path, 64);

    /* Temporary UUID */
    for (int i = 0; i < 16; i++) hdr.uuid[i] = rand() & 0xFF;

    /* ---- Send Header ---- */
    if (write(cfd, &hdr, sizeof(Header)) != sizeof(Header)) {
        perror("write header");
        close(file_fd); close(cfd); close(sfd);
        return 1;
    }

    /* ---- Receive ACK with offset (right now it is 0 only) ---- */
    uint64_t raw_offset;
    if (read(cfd, &raw_offset, sizeof(raw_offset)) != sizeof(raw_offset)) {
        perror("read ACK (Timeout or Error)");
        close(file_fd); close(cfd); close(sfd);
        return 1;
    }

    uint64_t offset = be64toh(raw_offset);
    if (offset > 0) {
        lseek(file_fd, offset, SEEK_SET);
    }

    printf("Server: Sending %lu bytes...\n", file_size - offset);
    stream_file_to_socket(cfd, file_fd, file_size - offset);

    close(file_fd);
    close(cfd);
    close(sfd);
    return 0;
}