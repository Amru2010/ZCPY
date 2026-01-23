section .text
global asm_receivefile

; RDI = fd_in, RSI = off_in, RDX = fd_out, RCX = off_out, r8 = len, r9 = flags
asm_receivefile:
    ; syscall params -> rdi = fd_in, rsi = off_in, rdx = fd_out, r10 = off_out, r8 = len, r9 = flags
    mov rax, 275     ; sys_splice
    mov r10, rcx     ; R10 is 4th arg for x86-64 syscalls
    syscall          ; RAX contains bytes moved or -errno
    ret

section .note.GNU-stack noalloc noexec nowrite progbits