.intel_syntax noprefix
.section .text
.global _start
.extern answer
_start:
    call answer
    mov edi, eax
    mov eax, 60
    syscall
.section .note.GNU-stack,"",@progbits
