# Import the Capstone library and necessary constants
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CsInsn

# Create a Capstone disassembler instance for ARMv7-M Thumb instructions
_md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
# It's not well documented, but you need to enable the 'detail' flag for some functionality
_md.detail = True

# Define a function to disassemble an ARM instruction
def disassemble_arm_instruction(instruction_bytes: bytes, memory_address) -> CsInsn:
    # Iterate through the disassembled instructions
    return next(_md.disasm(instruction_bytes, memory_address))

def create_disasm_list(ins_bytes_array: list, memory_addresses: list) -> list[CsInsn]:
    return [disassemble_arm_instruction(bytearray.fromhex(x), y) for x, y in zip(ins_bytes_array, memory_addresses)]

