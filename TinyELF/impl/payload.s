.intel_syntax noprefix
.global payload
.section .text
payload:
    cmp DWORD PTR [rip + zero], 0
    jne bad
    mov eax, DWORD PTR [rip + value]
    ret
bad:
    mov eax, 1
    ret
.section .data
value: .long 42
.section .bss
.balign 4
zero: .skip 4
.section .note.GNU-stack,"",@progbits
