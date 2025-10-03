import subprocess
from pathlib import Path
import os
from string import Template


def include_function_name_in_main(function_name: str,
                                  input_file: Path = Path("./asm/main_template.c"),
                                  output_file: Path = Path("./builds/main.c"),
                                  cyclespy_root: Path = Path("./cyclespy_files")) -> Path:
    prev_cwd = Path.cwd()
    os.chdir(cyclespy_root)

    if not Path(input_file).is_file():
        raise FileNotFoundError(f"Cannot find file {input_file}")

    with open(Path(input_file).resolve()) as f:
        src = Template(f.read())
        filled = src.substitute({"function_name": function_name})
        with open(Path(output_file).with_suffix(".c"), 'w') as g:
            g.write(filled)
            print(f"Function name replaced in {output_file.with_suffix('.c')}")

        os.chdir(prev_cwd)

        return Path(output_file)  # Does this work correctly with the CWD change?


def compile_contract(contract_name: str,
                     device: str,
                     contracts_folder: Path,
                     base_memory_location: int = 0x2000_0000,
                     builds_folder: Path = Path("./builds"),
                     make_file: Path = Path("./Makefile"),
                     opencm3_dir: Path = Path("./libopencm3"),
                     cyclespy_root: Path = Path("./cyclespy_files")) -> Path:
    # Store cwd and change cwd to new root
    prev_cwd = os.getcwd()
    os.chdir(cyclespy_root)

    # Get the absolute paths of the folders
    asm_contracts_folder = contracts_folder.resolve()

    output_path_folder = builds_folder.resolve() / device
    output_path_folder.mkdir(exist_ok=True)

    temp_asm_folder = output_path_folder / "asm"
    temp_asm_folder.mkdir(exist_ok=True)

    replace_base_adress_in_asm(Path(asm_contracts_folder / contract_name).with_suffix(".S"), temp_asm_folder,
                               base_memory_location)

    print(f"Temp contracts folder: {temp_asm_folder}")
    print(f"ELF/BIN output folder: {output_path_folder}")

    proc = subprocess.run(["make",
                           "-C", builds_folder.resolve(),  # Works like 'cd', changes the working directory of Make
                           "-f", make_file.resolve(),
                           f"DEVICE={device}",
                           f"ASM_CONTRACT={Path(contract_name).stem}",
                           f"ASM_CONTRACTS_FOLDER={temp_asm_folder.resolve()}",
                           f"OUTPUT_DIR={output_path_folder}",
                           f"OPENCM3_DIR={opencm3_dir.resolve()}"])

    print("The 'make' subprocess executed was: {}".format(proc.args))

    os.chdir(prev_cwd)

    return Path(output_path_folder).joinpath(Path(contract_name).stem + ".elf")


def replace_base_adress_in_asm(input_asm_file: Path, output_folder: Path, boot_address: int):
    with open(input_asm_file, "r") as input_file:
        content = input_file.read()

        # Replace the strings
        content = content.replace("base_address_low", "0x" + f"{boot_address:08x}"[-4:])
        content = content.replace("base_address_high", "0x" + f"{boot_address:08x}"[:4])

        # Open the output file in write mode
        with open(output_folder.joinpath(input_asm_file.name), "w") as output_file:
            output_file.write(content)

        print(
            f"Replaced memory addresses in file {input_asm_file.name}, saved in {output_folder.joinpath(input_asm_file)}")
