# import asm_test_creator as atc
from pathlib import Path
from string import Template
import math
import os


def create_asm_directory():
    Path("./asm-files").mkdir(exist_ok=True)


def create_asm_file(output_file_name: str,
                    random_asm_list: list[str],
                    template_file_name: str,
                    function_name: str,
                    split_file_in_parts: int = 1,
                    template_path: Path = Path("./asm/templates"),
                    output_path: Path = Path("./asm/tests"),
                    cyclespy_root: Path = Path("./cyclespy_files")
                    ) -> list[Path]:

    prev_cwd = Path.cwd()
    os.chdir(cyclespy_root)

    template_file_name = Path(template_file_name).with_suffix(".S")

    if not Path(output_path).is_dir():
        raise NotADirectoryError(f"{output_path} is not a directory, did you create this directory correctly?")

    if not Path(template_path).is_dir():
        raise NotADirectoryError(
            f"The template folder {template_path} does not exists, did you create this directory correctly?")

    if not Path(template_path / template_file_name).is_file():
        raise FileNotFoundError(f"The template file {template_file_name} cannot be found in {template_path}")

    parts_size = math.ceil(len(random_asm_list) / split_file_in_parts)

    output_files = []

    for part_nr in range(split_file_in_parts):

        random_asm = ""
        part = random_asm_list[parts_size * part_nr: (parts_size * (part_nr + 1)) + 1]
        # add the next instruction of the next part so the parts will not miss instruction combinations

        if part_nr == 0:
            # Add the last instruction before the first instruction, so the last+first instruction combination will
            # also be included
            part.insert(0, random_asm_list[-1])

        for asm in part:
            random_asm += f"        {asm}\n"

        random_asm = random_asm[:-1]  # Delete last newline

        # high, low = split_addr_to_high_and_low_string(starting_address)

        template_values = {
            'random_asm': random_asm,
            'function_name': function_name,
            # 'base_address_low': low,
            # 'base_address_high': high
        }

        with open(Path(template_path / template_file_name).resolve()) as template_file:
            src = Template(template_file.read())
            filled = src.substitute(template_values)
        if split_file_in_parts <= 1:
            output_file = Path(output_path / output_file_name).with_suffix(".S")
            with open(output_file, 'x') as out_file:
                out_file.write(filled)
            output_files.append(output_file)
        else:
            part_file_name = Path(output_file_name).stem + "_" + str(part_nr) + ".S"
            output_file = Path(output_path / Path(output_file_name).parent / part_file_name)
            with open(output_file, 'x') as out_file:
                out_file.write(filled)
            output_files.append(output_file)

    os.chdir(prev_cwd)

    return output_files


def create_device_specific_test(input_asm_file: Path, output_asm_file: Path, base_memory_location: int):
    high, low = split_addr_to_high_and_low_string(base_memory_location)

    template_values = {
        'base_address_low': low,
        'base_address_high': high
    }

    with open(input_asm_file.resolve()) as f:
        src = Template(f.read())
        filled = src.substitute(template_values)
        with open(output_asm_file.with_suffix(".S"), 'w') as f:
            f.write(filled)


def split_addr_to_high_and_low_string(address: int):
    if address > 0xFFFFFFFF:
        raise Exception("Address values should be <= 0xFFFFFFFF")

    low_address = '0x' + f'{address:08x}'[:4]
    high_address = '0x' + f'{address:08x}'[4:]

    return high_address, low_address


if __name__ == '__main__':
    create_asm_file("test.s", 0x10002000, atc.generate_memory_simple_random())
