import itertools
import random

# The basic syntax's for the 32 or 16-bit (thumb) memory instructions:
syntax = {
    "simple": "{op}{type}{w} {Rt}, [{Rn}]",
    "base_offset": "{op}{type}{w} {Rt}, [{Rn}, #{offset}]",  # immediate offset
    "pre-index": "{op}{type}{w} {Rt}, [{Rn}, #{offset}]!",
    "post-index": "{op}{type}{w} {Rt}, [{Rn}], #{offset}",
    "register_offset": "{op}{type}{w} {Rt}, [{Rn}, {Rm}]",
    "register_offset_shift": "{op}{type}{w} {Rt}, [{Rn}, {Rm}, LSL #{shift}]"
}

syntax_64 = [
    "opD{cond} Rt, Rt2, [Rn {, #offset }]",  # immediate offset, two words
    "opD{cond} Rt, Rt2, [Rn, #offset]!",  # pre-indexed, two words
    "opD{cond} Rt, Rt2, [Rn], #offset;"  # post-indexed, two words
]

operations = ["LDR", "STR"]

# Signed load instructions automatically convert non-signed values to signed values
types = ["b", "sb", "h", "sh", ""]  # Byte, Signed Byte, Halfword, Signed halfworld, Word (default)

registers = ['r2', 'r3', 'r4', 'r5', 'r6', 'r7']
# R0 is used to store the base memory location (Rn)
# R1 is used as a register offset (Rm)
# R0-R7 are the LOW-registers
# R8-R12 are the HIGH-registers and are only accessible by 32-bit instructions
# R13 is the Stack Pointer
# R14 is the Link register (return pointer)
# R15 is the Program Counter

conditions = [""]  # We are not going to care about conditions for now


def create_random_op(syntax_type: str, op='ldr', Rt=None, Rn="r0", Rm="r1", data_type=None, offset=-1, shift=0,
                     memory_alignment=4, wide=False) -> str:
    if Rt is None:
        Rt = random.choice(registers)

    if offset < 0:
        offset = random.randrange(0, 4095, memory_alignment)  # 4095 (0xFFF) is the max offset according to the M3 guide

    if type(data_type) is list:
        data_type = random.choice(data_type)
    elif data_type is None:
        data_type = ""

    return create_mem_instruction(syntax_type, op, Rt, Rn, Rm, data_type, offset, shift, wide)


def create_mem_instruction(syntax_type: str, op: str, Rt: str, Rn: str, Rm: str = "", data_type: str ="", offset: int = -1,
                shift: int = 0, wide: bool = False) -> str:
    return syntax[syntax_type].format(
        op=op,
        type=data_type,
        w=".w" if wide else "",
        Rt=Rt,
        Rn=Rn,
        offset=offset,
        Rm=Rm,
        shift=shift
    )


def generate_memory_walk(memory_byte_size: int, increment_steps: int = 1, all_wide=False, data_types=['b', 'sb']):
    # memory_byte_size = 8192  # 8KB
    # increment_bytes = 1

    generated_ins = []

    for i in range(0, int(memory_byte_size / increment_steps), increment_steps):

        generated_ins.append(create_random_op("base_offset", offset=(i % 4096),
                                              data_type=data_types,
                                              all_wide=all_wide))

        if i == 4095:
            generated_ins.append("mov r0, 0x0FFF")

    return generated_ins


def generate_memory_walk_post_index(memory_byte_size: int, increment_steps: int = 1):
    # memory_byte_size = 8192  # 8KB

    generated_ins = []

    for i in range(int(memory_byte_size / increment_steps)):
        generated_ins.append(create_random_op("post-index", offset=increment_steps, data_type=['b', 'sb']))

    return generated_ins


def generate_memory_simple_random(nr_of_ins: int):
    generated_ins = []

    for i in range(nr_of_ins):
        generated_ins.append(create_random_op("simple"))

    return generated_ins


def generate_memory_simple_random_offset(nr_of_ins: int):
    generated_ins = []

    for i in range(nr_of_ins):
        generated_ins.append(create_random_op("base_offset", memory_alignment=1))

    return generated_ins


def generate_pipeline_test(nr_of_ins: int):
    generated_ins = []

    for i in range(nr_of_ins):
        random_op = create_random_op("base_offset", memory_alignment=4)
        for j in range(4):
            generated_ins.append(random_op)

    return generated_ins


def generate_all_possible_ldr_str_instructions(
        rt_list=['r4', 'r5'],
        rn_list=['r0', 'r1'],
        rm_list=['r6', 'r7'],
        imm_list=[0, 4],
        shift_list=[0, 1, 2],
        ldr_data_types=types,
        str_data_types=["", "h", "b"],
        all_wide=True,
        extra_ins=None):
    ins_list = []
    if extra_ins is not None:
        ins_list = ins_list + extra_ins

    for syntax_type in ['base_offset', 'pre-index', 'post-index']:
        for rt, rn, imm, d_type in itertools.product(rt_list, rn_list, imm_list, ldr_data_types):
            ins_list.append(create_mem_instruction(syntax_type, 'ldr', rt, rn, offset=imm, data_type=d_type, wide=all_wide))

    for syntax_type in ['register_offset_shift']:
        for rt, rn, rm, d_type, shift in itertools.product(rt_list, rn_list, rm_list, ldr_data_types, shift_list):
            ins_list.append(
                create_mem_instruction(syntax_type, 'ldr', rt, rn, Rm=rm, data_type=d_type, shift=shift, wide=all_wide))

    for syntax_type in ['base_offset', 'pre-index', 'post-index']:
        for rt, rn, imm, d_type in itertools.product(rt_list, rn_list, imm_list, str_data_types):
            ins_list.append(create_mem_instruction(syntax_type, 'str', rt, rn, offset=imm, data_type=d_type, wide=all_wide))

    for syntax_type in ['register_offset_shift']:
        for rt, rn, rm, d_type, shift in itertools.product(rt_list, rn_list, rm_list, str_data_types, shift_list):
            ins_list.append(
                create_mem_instruction(syntax_type, 'str', rt, rn, Rm=rm, data_type=d_type, shift=shift, wide=all_wide))

    return ins_list


def generate_every_possible_ins_combination(ins_list):
    combination_list = deBruijn(2, len(ins_list))

    ins_output = [ins_list[x] for x in combination_list]
    return ins_output


def deBruijn(n, k):
    '''
    An implementation of the FKM algorithm for generating the de Bruijn
    sequence containing all k-ary strings of length n, as described in
    "Combinatorial Generation" by Frank Ruskey.
    '''

    a = [0] * (n + 1)

    def gen(t, p):
        if t > n:
            for v in a[1:p + 1]:
                yield v
        else:
            a[t] = a[t - p]

            for v in gen(t + 1, p):
                yield v

            for j in range(a[t - p] + 1, k):
                a[t] = j
                for v in gen(t + 1, t):
                    yield v

    return gen(1, 1)


if __name__ == '__main__':
    sequence = generate_all_possible_ldr_str_instructions(extra_ins=['mov r8, r8'])
    ins_list = generate_every_possible_ins_combination(sequence)
    print(sequence)
    print(len(ins_list))
