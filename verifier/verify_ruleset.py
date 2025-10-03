from capstone import arm_const
import numpy as np
import pandas as pd
import cyclespy.verifier.verify_results as verify_results
from abc import ABC, abstractmethod


class RuleSet(ABC):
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

    def __init__(self):
        pass

    @abstractmethod
    def create_expected_cycle_column(self, df_input: pd.DataFrame) -> pd.DataFrame:
        pass

    def verify(self, results_df: pd.DataFrame) -> pd.DataFrame:
        results_extended = verify_results.create_extra_columns(results_df)
        return self.create_expected_cycle_column(df_input=results_extended)


class CortexM3Ruleset(RuleSet):
    def create_expected_cycle_column(self, df_input):
        # Set the default expected cycle duration for every instruction to one
        df_input['expected_cycles'] = 1

        # Extract the instruction id from the capstone objects
        ins_id = df_input['capstone_ins'].apply(lambda x: x.id)

        # Check if the instruction ID's match the LDR or STR instructions we are testing
        rule_is_ldr = np.isin(ins_id, self.supported_LDR)
        rule_is_str = np.isin(ins_id, self.supported_STR)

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
        # df_input.loc[rule_str_str & ~rule_str_reg_str, 'expected_cycles'] += 1
        df_input.loc[rule_str_ldr & ~rule_str_reg_ldr, 'expected_cycles'] += 1

        read_write_columns = df_input[['addr_regs']]
        read_write_columns = read_write_columns.join(df_input[['reg_writes']].shift(1))

        rule_read_after_write = read_write_columns.apply(
            lambda x: len(set(x['addr_regs']) & set(x['reg_writes'])) > 0 if not x.isnull().any() else False, 1)
        df_input['raw'] = rule_read_after_write

        df_input.loc[(rule_read_after_write | writeback) & (rule_ldr_ldr | rule_ldr_str), 'expected_cycles'] += 1
        df_input.loc[rule_read_after_write & rule_str_str, 'expected_cycles'] += 1

        df_input['holds_to_spec'] = df_input['cycles'] == df_input['expected_cycles']
        df_input.loc[~(rule_is_str | rule_is_ldr), 'holds_to_spec'] = True
        df_input['memory_ins'] = rule_is_str | rule_is_ldr

        return df_input

class CortexM4Ruleset(RuleSet):
    def create_expected_cycle_column(self, df_input):
        # Set the default expected cycle duration for every instruction to one
        df_input['expected_cycles'] = 1

        # Extract the instruction id from the capstone objects
        ins_id = df_input['capstone_ins'].apply(lambda x: x.id)

        # Check if the instruction ID's match the LDR or STR instructions we are testing
        rule_is_ldr = np.isin(ins_id, self.supported_LDR)
        rule_is_str = np.isin(ins_id, self.supported_STR)

        # Check for writeback (pre/post-indexed) by reading the 'writeback' field in the capstone object
        writeback = df_input['capstone_ins'].apply(lambda x: x.writeback)
        df_input['writeback'] = writeback

        # Check if instruction is store with register offset, as this instruction has different rules
        rule_is_str_reg = rule_is_str & df_input['addr_regs'].apply(lambda x: len(x) > 1)
        

        # Construct rules for detecting instruction combinations ldr-LDR-STR-STR-STR-ldr and ldr-str
        rule_ldr_ldr = (rule_is_ldr & np.roll(rule_is_ldr, 1))
        rule_str_str = (rule_is_str & np.roll(rule_is_str, 1))
        rule_str_ldr = (np.roll(rule_is_str, 1) & rule_is_ldr)
        rule_ldr_str = (np.roll(rule_is_ldr, 1) & rule_is_str)        

        # Read after Write
        read_write_columns = df_input[['addr_regs']]
        read_write_columns = read_write_columns.join(df_input[['reg_writes']].shift(1))

        rule_read_after_write = read_write_columns.apply(
            lambda x: len(set(x['addr_regs']) & set(x['reg_writes'])) > 0 if not x.isnull().any() else False, 1)
        df_input['raw'] = rule_read_after_write
        
        #Write after Write
        write_write_columns = df_input[['reg_writes']]
        write_write_columns = write_write_columns.join(df_input[['reg_writes']].shift(1), rsuffix='_right')
        
        rule_write_after_write = write_write_columns.apply(
            lambda x: len(set(x['reg_writes']) & set(x['reg_writes_right'])) > 1 if not x.isnull().any() else False, 1)
        
        #Pre/Post indexed, There is probably a better way to check this
        pre_indexed = df_input['arguments'].apply(lambda x: x.endswith("!"))
        post_indexed = df_input['arguments'].apply(lambda x: x.endswith("], #0") or x.endswith("], #4"))
        
        # The default expected cycle values for the instructions are based on the last recorded instruction in debug state
        df_input.loc[rule_is_ldr, 'expected_cycles'] = 2
        df_input.loc[rule_is_str, 'expected_cycles'] = 1
        df_input.loc[rule_is_str_reg, 'expected_cycles'] = 2
        
        ## Subtract or add cycles based on the preceding instruction
        
        # STR-LDR
        df_input.loc[rule_str_ldr & ~np.roll(rule_is_str_reg, 1), 'expected_cycles'] += 1
        
        # LDR-STR
        df_input.loc[rule_ldr_str, 'expected_cycles'] -= 1
        
        # LDR-LDR
        df_input.loc[rule_ldr_ldr, 'expected_cycles'] -= 1
        df_input.loc[rule_ldr_ldr & rule_write_after_write & pre_indexed  & np.roll(pre_indexed, 1) , 'expected_cycles'] += 1
        df_input.loc[rule_ldr_ldr & rule_write_after_write & rule_read_after_write & post_indexed & np.roll(post_indexed, 1) , 'expected_cycles'] += 1
        
        # (~LDR)-LDR-STR, or is this a coincidence?
        df_input.loc[~np.roll(rule_is_ldr, 2) & rule_ldr_str & rule_read_after_write & np.roll(writeback, 1), 'expected_cycles'] += 1
        
        # STR-STR
        df_input.loc[rule_str_str & rule_read_after_write, 'expected_cycles'] += 1
        
        # OTHER-(LDR/STR)
        df_input.loc[~np.roll((rule_is_str|rule_is_ldr), 1) & (rule_is_str | rule_is_ldr) & ~rule_is_str_reg , 'expected_cycles'] += 1
        
        # Table annotation
        df_input['holds_to_spec'] = df_input['cycles'] == df_input['expected_cycles']
        df_input.loc[~(rule_is_str | rule_is_ldr), 'holds_to_spec'] = True
        df_input['memory_ins'] = rule_is_str | rule_is_ldr
        
        
        return df_input
