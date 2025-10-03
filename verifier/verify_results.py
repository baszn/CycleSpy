import numpy as np
from .verify_capstone_helper import *
from capstone import arm_const

supported_LDR = [
    arm_const.ARM_INS_LDR,
    arm_const.ARM_INS_LDRB,
    arm_const.ARM_INS_LDRD,
    arm_const.ARM_INS_LDRH,
    arm_const.ARM_INS_LDRSB,
    arm_const.ARM_INS_LDRSH,
]

supported_STR = [
    arm_const.ARM_INS_STR,
    arm_const.ARM_INS_STRB,
    arm_const.ARM_INS_STRD,
    arm_const.ARM_INS_STRH
]


def create_memory_alignment_column_capstone(df_input):
    df_input['aligned'] = True
    ins_id = df_input['capstone_ins'].apply(lambda x: x.id)

    unaligned_filter = (
        # Halfword needs to be 2-byte aligned
            ((np.isin(ins_id, [arm_const.ARM_INS_LDRH, arm_const.ARM_INS_LDRSH, arm_const.ARM_INS_STRH])) &
             (df_input['memory_location'] % 2 != 0)) |
            # Normal LDR/STR needs to be 4-byte aligned
            ((np.isin(ins_id, [arm_const.ARM_INS_LDR, arm_const.ARM_INS_STR])) &
             (df_input['memory_location'] % 4 != 0)))

    df_input.loc[unaligned_filter, 'aligned'] = False

    return df_input


def create_instruction_aligned_column(df_input):
    df_input['aligned_ins'] = \
        ((df_input['ins_bytes'].apply(int, base=16) > 0xffff) & (df_input["pc"] % 4 == 0)) | \
        ((df_input['ins_bytes'].apply(int, base=16) <= 0xffff) & (df_input["pc"] % 2 == 0))

    return df_input


def create_cycle_column(df_input):
    # df_input['DWT_CYCCNTR'] = df_input['DWT_CYCCNTR'] - df_input["DWT_CYCCNTR"][0]
    # df_input['DWT_LSUCNTR'] = df_input['DWT_LSUCNTR'] - df_input["DWT_LSUCNTR"][0]
    df_input['cycles'] = df_input['DWT_CYCCNTR'].shift(-1, fill_value=0) - df_input['DWT_CYCCNTR']

    return df_input


def __calculate_memory_location(df_row):
    ins = df_row['capstone_ins']

    for op in ins.operands:
        if op.type == arm_const.ARM_OP_MEM:
            base_val = df_row[ins.reg_name(op.mem.base)]
            index_val = 0

            if op.mem.index != 0:
                index_val = df_row[ins.reg_name(op.mem.index)]
                # index_val = index_val << op.mem.lshift - https://github.com/capstone-engine/capstone/issues/1848
                index_val = index_val << op.shift.value

            return base_val + index_val + op.mem.disp

    return 0


def __get_address_registers(df_row):
    ins = df_row['capstone_ins']
    address_registers = []

    for op in ins.operands:
        if op.type == arm_const.ARM_OP_MEM:
            address_registers.append(ins.reg_name(op.mem.base))

            if op.mem.index != 0:
                address_registers.append(ins.reg_name(op.mem.index))

    return address_registers


def create_memory_location_column(df_input):
    df_input['memory_location'] = df_input.apply(__calculate_memory_location, 1)

    return df_input


def create_address_registers_column(df_input):
    df_input['addr_regs'] = df_input.apply(__get_address_registers, 1)

    return df_input


def create_reg_read_written_columns(df_input):
    reads = []
    writes = []

    for ins in df_input['capstone_ins']:
        (read_reg, write_reg) = ins.regs_access()
        reads.append([ins.reg_name(x) for x in read_reg])
        writes.append([ins.reg_name(y) for y in write_reg])

    df_input['reg_reads'] = reads
    df_input['reg_writes'] = writes

    return df_input


def create_expected_cycle_column(df_input):
    # Set the default expected cycle duration for every instruction to one
    df_input['expected_cycles'] = 1

    # Extract the instruction id from the capstone objects
    ins_id = df_input['capstone_ins'].apply(lambda x: x.id)

    # Check if the instruction ID's match the LDR or STR instructions we are testing
    rule_is_ldr = np.isin(ins_id, supported_LDR)
    rule_is_str = np.isin(ins_id, supported_STR)

    # Check for writeback (pre/post-indexed) by reading the 'writeback' field in the capstone object
    writeback = df_input['capstone_ins'].apply(lambda x: x.writeback)
    df_input['writeback'] = writeback

    # Check if instruction is store with register offset, as this instruction has different rules
    rule_is_str_reg = rule_is_str & df_input['addr_regs'].apply(lambda x: len(x) > 1)

    # Construct rules for detecting instruction combinations ldr-ldr, str-str, str-ldr and ldr-str
    rule_ldr_ldr = (rule_is_ldr & np.roll(rule_is_ldr, 1))
    rule_str_str = (rule_is_str & np.roll(rule_is_str, 1))
    rule_str_ldr = (np.roll(rule_is_str, 1) & rule_is_ldr)
    rule_ldr_str = (np.roll(rule_is_ldr, 1) & rule_is_str)

    # Construct special rules for detection str-reg-offset/str-ldr
    # rule_str_reg_str_reg = (rule_is_str_reg & np.roll(rule_is_str_reg, 1))
    rule_str_reg_str = (np.roll(rule_is_str_reg, 1) & rule_is_str)
    rule_str_reg_ldr = (np.roll(rule_is_str_reg, 1) & rule_is_ldr)

    # The default expected cycle values for the instructions are based on the last recorded instruction in debug state
    df_input.loc[rule_is_ldr, 'expected_cycles'] = 2
    df_input.loc[rule_is_str, 'expected_cycles'] = 1
    df_input.loc[rule_is_str_reg, 'expected_cycles'] = 2

    # Subtract or add cycles based on the preceding instruction
    df_input.loc[rule_ldr_ldr, 'expected_cycles'] -= 1
    df_input.loc[rule_ldr_str, 'expected_cycles'] -= 1
    df_input.loc[rule_str_str & ~rule_str_reg_str, 'expected_cycles'] += 1
    df_input.loc[rule_str_ldr & ~rule_str_reg_ldr, 'expected_cycles'] += 1

    read_write_columns = df_input[['addr_regs']]
    read_write_columns = read_write_columns.join(df_input[['reg_writes']].shift(1))

    rule_read_after_write = read_write_columns.apply(
        lambda x: len(set(x['addr_regs']) & set(x['reg_writes'])) > 0 if not x.isnull().any() else False, 1)
    df_input['raw'] = rule_read_after_write

    df_input.loc[(rule_read_after_write | writeback) & (rule_ldr_ldr | rule_ldr_str), 'expected_cycles'] += 1

    df_input['holds_to_spec'] = df_input['cycles'] == df_input['expected_cycles']
    df_input.loc[~(rule_is_str | rule_is_ldr), 'holds_to_spec'] = True
    df_input['memory_ins'] = rule_is_str | rule_is_ldr

    return df_input


def create_corrected_cycle_column(df_input):
    raise NotImplementedError


def create_extra_columns(df_input):
    df_input['capstone_ins'] = create_disasm_list(df_input["ins_bytes"], df_input["pc"])
    df_input = df_input.reset_index()  # Create index column that matches capstone_list
    df_input = create_reg_read_written_columns(df_input)
    df_input = create_address_registers_column(df_input)
    df_input = create_cycle_column(df_input)
    df_input = create_memory_location_column(df_input)
    df_input = create_memory_alignment_column_capstone(df_input)
    df_input = create_instruction_aligned_column(df_input)
    df_input = create_expected_cycle_column(df_input)

    return df_input
