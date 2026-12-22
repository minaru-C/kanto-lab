ENTRY(box)
SECTIONS
{
    . = BASE;
    .image : { KEEP(*(.entry)) *(.text*) . = ALIGN(8); *(.rodata*) *(.data*) *(.got*) . = ALIGN(8); *(.bss*) *(COMMON) . = ALIGN(8); BYTE(0) . = ALIGN(8); }
    /DISCARD/ : { *(.ARM.*) *(.comment) *(.debug*) *(.note*) }
}
