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

int main(int argc, char *argv[])
{
    if (argc != 2) {
        fprintf(stderr, "Usage: %s <server_ip>\n", argv[0]);
        return 1;
    }
    int sfd = socket(AF_INET, SOCK_STREAM, 0);
    if (sfd < 0) { perror("socket"); return 1; }

    struct sockaddr_in addr = { .sin_family = AF_INET, .sin_port = htons(PORT) };
    if (inet_pton(AF_INET, argv[1], &addr.sin_addr) <= 0) {
        fprintf(stderr, "Invalid IP address: %s\n", argv[1]);
        return 1;
    }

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

    char raw_name[65] = {0};
    memcpy(raw_name, hdr.filename, 64);
    // SANITIZE the filename to avoid ../../ type of attacks get the basename
    char filename[65] = {0};
    sanitize_filename(filename, raw_name);

    // temp file till the download is complete then the will change name atomically and remove .part
    char temp_filename[128];
    snprintf(temp_filename, sizeof(temp_filename), ".%s.part", filename);

    printf("Downloading: %s -> %s (%lu bytes)\n", filename, temp_filename, file_size);

    int out_fd = open(temp_filename, O_WRONLY | O_CREAT | O_TRUNC, 0644);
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

    close(out_fd); 

    if (received_bytes == (long)file_size) {
        // atomic renaming of filename
        if (rename(temp_filename, filename) < 0) {
            perror("Final rename failed");
            return 1;
        }
        printf("Success: Saved as '%s'\n", filename);
    } else {
        fprintf(stderr, "Error: Incomplete transfer (%ld/%lu). Partial file kept at '%s'\n", 
                received_bytes, file_size, temp_filename);
        // Optional: unlink(temp_filename); // to delete garbage
        return 1;
    }
    close(sfd);
    return 0;
}