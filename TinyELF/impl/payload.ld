ENTRY(payload)
PHDRS { code PT_LOAD FLAGS(5); data PT_LOAD FLAGS(6); }
SECTIONS {
    . = 0x40001000;
    .text : { *(.text) } :code
    . = ALIGN(0x1000);
    .data : { *(.data) } :data
    .bss : { *(.bss) } :data
    /DISCARD/ : { *(.note*) *(.eh_frame*) }
}
