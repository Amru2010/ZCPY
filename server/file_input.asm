section .text
global asm_sendfile

; RDI = out_fd, RSI = in_fd, RDX = offset_ptr, RCX = count
asm_sendfile:
    ; syscall params -> rdi = out_fd, rsi = in_fd, rdx = offset, r10 = count 
    mov rax, 40      ; sys_sendfile
    mov r10, rcx     ; R10 is 4th arg for x86-64 syscalls
    syscall          ; RAX contains bytes sent or -errno
    ret

section .note.GNU-stack noalloc noexec nowrite progbits