#ifndef PROTOCOL_H
#define PROTOCOL_H

#include <stdint.h>

typedef struct __attribute__((packed)){
    uint32_t magic;
    uint8_t uuid[16];
    uint64_t file_size;
    uint64_t last_mod;
    uint16_t name_len;
    char filename[64];
    uint8_t reserved[26];
} Header;
#endif