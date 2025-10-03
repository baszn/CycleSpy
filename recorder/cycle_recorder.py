from pyocd.debug.elf.symbols import ELFSymbolProvider
from pyocd.core.target import Target
import pyocd.core.session
from enum import Enum

from tqdm import tqdm
import capstone
from pathlib import Path


class RecordMode(Enum):
    LOOP = 0
    SIMPLE = 1
    SIMPLEANDLOOP = 2


class Recorder:
    register_names = ['pc', 'r0', 'r1', 'r2', 'r3', 'r4', 'r5', 'r6', 'r7', 'r8', 'r9', 'r10',
                      'r11', 'r12', 'sp', 'lr']

    DWT_CTRL = 0xE0001000  # DWT Control Register
    SCB_DEMCR = 0xE000EDFC  # Exception and Monitor Control Register
    dwt_perf_counters = {"DWT_CYCCNTR": 0xE0001004,  # Counts the number of cycles
                         "DWT_CPICNTR": 0xE0001008,  # Counts additional cycles multi-cycle instr./fetch stalls
                         "DWT_SLEEPCNTR": 0xE0001010,  # Counts cycles processor sleeping
                         "DWT_LSUCNTR": 0xE0001014,  # Counts additional cycles LDR/STR instructions
                         "DWT_FOLDCNT": 0xE0001018}  # Counts each instruction that takes 0-cycles (folded)

    disasm_info = ["dissasm_addr", "mnemonic", "ins_bytes", "arguments"]

    # Other DWT counters:
    # "CDWT_EXCCNTR": 0xE000100
    # Exception counter, crashes when read, probably needs some special configuration
    # "DWT_PCSR": 0xE000101C
    # Essentially the same as the PC

    def cycle_counter_clear(self):
        self.__target.write32(0xE0001004, 0)

    def dwt_counters_clear(self):
        for address in self.dwt_perf_counters.values():
            self.__target.write32(address, 0)

    def dwt_counters_print(self):
        for counter, address in self.dwt_perf_counters.items():
            print(f"{counter}: " + str(self.__target.read32(address)))

    def cycle_counter_read(self):
        cycle_count = self.__target.read_memory_block32(0xE0001004, 1)[0]
        # print(f"Cycle count: {cycle_count}")
        return cycle_count

    def print_dwt_control_register(self):
        DWT_CONTROL_val = self.__target.read32(self.DWT_CTRL)

        print("DWT_CONTROL value hex: 0x%X" % DWT_CONTROL_val)
        print(f"DWT_CONTROL value bin: {bin(DWT_CONTROL_val)}")

    def enable_dwt_counters(self):
        dwt_bits_to_enable = 0b10000_000_011101_0000000000000000_1
        current_dwt = self.__target.read32(self.DWT_CTRL)

        self.__target.write32(self.DWT_CTRL, dwt_bits_to_enable | current_dwt)
        print("Enabled DWT counters")
        self.print_dwt_control_register()

    def __init__(self, session: pyocd.core.session,
                 target_elf: Path,
                 breakpoint_symbol: str,
                 nr_of_instructions: int = -1,
                 debug=False):
        print("Recorder created")
        self.target_elf = target_elf
        self.breakpoint_symbol = breakpoint_symbol
        self.nr_of_instructions: int = nr_of_instructions
        self.debug = debug
        self.__target = session.target
        if not self.__target:
            raise Exception("No target found, check if session has been started correctly")
        self.__target.elf = str(target_elf.resolve())

    def print_pc(self, message=""):
        pc = self.__target.read_core_register('pc')
        print("pc %s: 0x%X" % (message, pc))

    def print_register_values(self):
        reg_values = self.get_register_values()
        for k, v in reg_values.items():
            print(f"{k}: {v}")

    def record(self, record_method: RecordMode = RecordMode.LOOP) -> tuple[dict, RecordMode]:
        self.__target.reset_and_halt()
        self.print_pc("Start (PC) address:")
        self.enable_dwt_counters()

        breakpoint_addr = self.get_symbol_address(self.breakpoint_symbol)

        if breakpoint_addr is None:
            raise Exception(f"Cannot find '{self.breakpoint_symbol}' symbol in the ELF file")

        print(f"Setting breakpoint for '{self.breakpoint_symbol}' at address "
              f"0x{breakpoint_addr:08x} and continue until this breakpoint is hit...")
        print("--- When this part takes too long, something wrong happened causing the breakpoint not to hit ---")
        self.__target.set_breakpoint(breakpoint_addr, Target.BreakpointType.HW)
        self.continue_until_halted()

        # The one bit difference probably comes from the last bit being 1 as it's being run in thumb mode
        assert self.__target.read_core_register('pc') == breakpoint_addr - 1

        self.__target.remove_breakpoint(breakpoint_addr)

        self.dwt_counters_clear()

        memory_addresses = []

        try:
            RecordMode(record_method)
        except ValueError:
            raise Exception(f"Invalid record mode: {record_method}")

        if record_method == RecordMode.SIMPLE or record_method == RecordMode.SIMPLEANDLOOP:
            print("--- Starting to record in SIMPLE mode ---")
            print("Starting the collection of memory addresses and recording of the state at the same time...")

            if self.nr_of_instructions < 0:
                for address in self.get_memory_addresses_until_breakpoint(breakpoint_addr):
                    memory_addresses.append(address)
                    yield self.get_register_values(), RecordMode.SIMPLE
            else:
                for address in tqdm(self.get_memory_addresses_next_instructions(self.nr_of_instructions),
                                    total=self.nr_of_instructions):
                    memory_addresses.append(address)
                    yield self.get_register_values(), RecordMode.SIMPLE

        if record_method == RecordMode.LOOP or record_method == RecordMode.SIMPLEANDLOOP:
            print("--- Starting to record in LOOP mode ---")

            if len(memory_addresses) == 0:
                print("Starting to collect memory addresses for LOOP recording")
                if self.nr_of_instructions < 0:
                    memory_addresses = list(self.get_memory_addresses_until_breakpoint(breakpoint_addr))
                else:
                    for address in tqdm(self.get_memory_addresses_next_instructions(self.nr_of_instructions),
                                        total=self.nr_of_instructions):
                        memory_addresses.append(address)
            else:
                print("Memory addresses already collected, no need to recollect")

            yield from self.record_instructions_in_loop(memory_addresses, breakpoint_addr)

        print("--- Recording completed ---")

    def record_instructions_in_loop(self, memory_addresses, breakpoint_start_addr):

        nr_of_instructions = len(memory_addresses)

        self.continue_until_address(breakpoint_start_addr)

        print(f"Starting to record {nr_of_instructions} instructions...")
        for ins_nr in tqdm(range(nr_of_instructions)):
            self.__target.set_breakpoint(memory_addresses[ins_nr], Target.BreakpointType.HW)
            self.dwt_counters_clear()
            self.continue_until_halted()

            yield self.get_register_values(), RecordMode.LOOP

            self.__target.remove_breakpoint(memory_addresses[ins_nr])

            self.continue_until_address(breakpoint_start_addr)

    def continue_until_address(self, address):
        if self.__target.read_core_register('pc') != address - 1:
            self.__target.set_breakpoint(address, Target.BreakpointType.HW)
            self.continue_until_halted()
            self.__target.remove_breakpoint(address)

    def continue_until_halted(self):
        self.__target.resume()
        # Wait until halt (i.e. breakpoint) is hit.
        while self.__target.get_state() != Target.State.HALTED:
            pass

    def get_memory_addresses_until_breakpoint(self, breakpoint_address):

        if self.__target.get_state() != Target.State.HALTED:
            raise Exception("Target needs to be halted to get memory addresses")

        self.__target.step()

        nr_of_ins = 0

        print("Collecting starting addresses and counting number of instructions...")

        for item in self.__record_next_memory_address():
            nr_of_ins += 1
            print(f"\rNumber of instructions: {nr_of_ins}", end='')

            if self.__target.read_core_register('pc') == breakpoint_address - 1:
                break

            yield item

        print("")

    def get_memory_addresses_next_instructions(self, nr_of_instructions: int) -> list[int]:
        if self.__target.get_state() != Target.State.HALTED:
            raise Exception("Target needs to be halted to get memory addresses")

        self.__target.step()

        print(f"Collecting starting addresses for the next {nr_of_instructions} instructions:")
        # for offset in tqdm(range(nr_of_instructions)):
        yield from self.__record_next_memory_address(max_nr_of_instructions=self.nr_of_instructions)

    def __record_next_memory_address(self, max_nr_of_instructions: int = -1):
        memory_addresses = []
        force_continue = False
        nr_of_instructions = 0

        while (nr_of_instructions < max_nr_of_instructions) or max_nr_of_instructions < 0:
            # print("next loop")
            nr_of_instructions += 1
            self.__target.step()
            new_memory_offset = self.__target.read_core_register('pc')

            if self.debug:
                print(f"Collected starting address: {new_memory_offset:08x}")
                print(self.disasm_instruction(new_memory_offset))

            if (new_memory_offset not in memory_addresses) or force_continue:
                memory_addresses.append(new_memory_offset)
            else:
                print("\nWARNING: duplicated memory addresses detected!\n"
                      "The device could be in an exception state caused "
                      "likely by an invalid assembly instruction or an unsupported branch/jump has been taken.\n"
                      "Debug info:"
                      )
                self.print_register_values()
                choice = input("Do you want to continue execution? y/[N]")

                if choice.lower() != "y":
                    raise Exception("Recording aborted by user")
                else:
                    print("Recording will continue, note that it's likely the recorder will get stuck in a loop!")
                    force_continue = True

            yield new_memory_offset

    def get_symbol_address(self, symbol_name):
        provider = ELFSymbolProvider(self.__target.elf)
        # self.__target.elf.symbol_decoder.get_symbol_for_address()
        random_asm_addr = provider.get_symbol_value(symbol_name)
        return random_asm_addr

    def get_recorded_field_names(self) -> list:
        return self.register_names + list(self.dwt_perf_counters.keys()) + self.disasm_info

    def get_register_values(self) -> {}:

        register_values = {}

        # Read dwt counters first so reading the other regs don't influence them
        for counter, address in self.dwt_perf_counters.items():
            register_values[counter] = self.__target.read32(address)

        # Read reg values
        for register in self.register_names:
            register_values[register] = self.__target.read_core_register(register)
            # print("%s: 0x%X" % (register, register_values[register]))

        # This disassembly code is loosely based on:
        # https://github.com/pyocd/pyOCD/blob/3ea6ec0965f31b0258881bbbdeaf85e163dfc98f/pyocd/commands/commands.py#L1731
        # Since we're disassembling, make sure the Thumb bit is cleared.
        current_address = self.__target.read_core_register("pc") & ~1
        current_instruction = self.__target.read_memory_block8(current_address, 4)

        md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)
        disasm_instructions = md.disasm(bytes(bytearray(current_instruction)), current_address)

        # We only need to know the first instruction in the 32-bit value
        i = next(disasm_instructions)

        hexBytes = ''
        for b in i.bytes:
            hexBytes += '%02x' % b

        # text = "{addr:#010x}:{pc_marker:#010x} {bytes:<10}{mnemonic:<8}{args}\n".format(
        #     addr=i.address, pc_marker=current_address, bytes=hexBytes, mnemonic=i.mnemonic, args=i.op_str)
        #
        # print(text)

        if "mnemonic" in self.disasm_info:
            register_values["mnemonic"] = i.mnemonic
        if "dissasm_addr" in self.disasm_info:
            register_values["dissasm_addr"] = i.address
        if "arguments" in self.disasm_info:
            register_values["arguments"] = i.op_str
        if "ins_bytes" in self.disasm_info:
            register_values["ins_bytes"] = hexBytes

        return register_values

    def disasm_instruction(self, instruction_address):

        # Thumb mode
        instruction_address = instruction_address & ~1

        current_instruction = self.__target.read_memory_block8(instruction_address, 4)

        md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)
        disasm_instructions = md.disasm(bytes(bytearray(current_instruction)), instruction_address)

        # We only need to know the first instruction in the 32-bit value
        i = next(disasm_instructions)

        hexBytes = ''
        for b in i.bytes:
            hexBytes += '%02x' % b

        text = "{addr:#010x}:{pc_marker:#010x} {bytes:<10}{mnemonic:<8}{args}\n".format(
            addr=i.address, pc_marker=instruction_address, bytes=hexBytes, mnemonic=i.mnemonic, args=i.op_str)

        return text
