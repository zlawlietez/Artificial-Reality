SECTIONS
{
  . = 0x10000;
  .text : { *(.entry) *(.text*) *(.rdata*) *(.rodata*) }
  .unexpected : { *(.data*) *(.bss*) *(COMMON) *(.idata*) }
  /DISCARD/ : { *(.comment*) *(.eh_frame*) *(.pdata*) *(.xdata*) *(.debug*) }
}
ASSERT(boot == 0x10000, "entry")
ASSERT(SIZEOF(.text) <= 0x10000, "size")
ASSERT(SIZEOF(.unexpected) == 0, "data")
