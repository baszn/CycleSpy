from __future__ import annotations
from typing import Optional
from pyocd.core.session import Session
from cyclespy import board_helper

import os
from pathlib import Path
from cyclespy.generator import contract_compiler
from cyclespy.generator import asm_file_creator
import copy
import math
import json
import re


class AsmFile:

    def __init__(self, function_name: str, file_path: Optional[Path] = None,
                 cyclespy_files_root: Path = Path("./cyclespy_files"), part_nr: int = -1) -> None:

        self.file_path = file_path
        self.cyclespy_files_root = cyclespy_files_root.resolve()

        # -1 if it is the only part, otherwise this value will indicate the part number from 0 to N parts
        self.part_nr = part_nr

        self.function_name = function_name

    def get_file_path(self) -> Path:
        return self.file_path

    def get_part_nr(self) -> int:
        return self.part_nr

    def set_part_nr(self, part_nr: int) -> None:
        self.part_nr = part_nr

    def compile(self, device: str, base_memory_location: int,
                opencm3_dir: Path = Path("./libopencm3")) -> Path:

        if self.file_path is None:
            raise Exception("The ASM file is not created or specified yet")

        contract_compiler.include_function_name_in_main(self.function_name, cyclespy_root=self.cyclespy_files_root)

        self.elf_path = contract_compiler.compile_contract(contract_name=self.file_path.name,
                                                           device=device,
                                                           contracts_folder=self.file_path.parent,
                                                           base_memory_location=base_memory_location,
                                                           opencm3_dir=opencm3_dir,
                                                           cyclespy_root=self.cyclespy_files_root
                                                           )

        return self.elf_path

    def compile_for_session(self, session: Session, opencm3_dir: Path = Path("./libopencm3")):
        target_name = board_helper.get_target_name(session)
        ram_mem_location = board_helper.get_ram_start_location(session)

        return self.compile(target_name, ram_mem_location, opencm3_dir=opencm3_dir)

    @staticmethod
    def import_by_name(test_name: str, function_name: str, location: Path = Path("./asm/tests"),
                       cyclespy_files_root: Path = Path("./cyclespy_files")) -> AsmFile:

        test_location = Path(cyclespy_files_root / location).resolve()
        file = test_location / Path(test_name).with_suffix(".S")

        if not file.is_file():
            raise FileNotFoundError(f"File {file} is not found")

        return AsmFile(function_name, file, cyclespy_files_root=cyclespy_files_root)

    @staticmethod
    def import_parts_by_name(test_name: str, function_name: str, nr_of_parts: int,
                             location: Path = Path("./asm/tests"),
                             cyclespy_files_root: Path = Path("./cyclespy_files")) -> list[AsmFile]:

        parts: list[AsmFile] = []

        for part_nr in range(nr_of_parts):
            file_name = str(Path(test_name).with_suffix("")) + f"_{part_nr}"
            asm_file = AsmFile.import_by_name(file_name, function_name,
                                              location=location.joinpath(Path(test_name).with_suffix("")),
                                              cyclespy_files_root=cyclespy_files_root)
            asm_file.set_part_nr(part_nr)
            parts.append(asm_file)

        return parts

    @staticmethod
    def find_by_name(test_name: str,
                     function_name: str,
                     include_parts=True,
                     test_location: Path = Path("./asm/tests"),
                     cyclespy_files_root: Path = Path("./cyclespy_files")) -> list[AsmFile]:

        single_test_location = Path(cyclespy_files_root / test_location)
        parts_location = Path(cyclespy_files_root / test_location).joinpath(test_name).with_suffix("")

        search_patterns = [
            Path(test_name).with_suffix(".S").name,
            Path(test_name).with_suffix('').name + "_*.S"
        ]

        file_paths = []

        for pattern in search_patterns:
            if include_parts and parts_location.is_dir():
                for file in parts_location.glob(pattern):
                    file_paths.append(file)

            if single_test_location.is_dir():
                for file in single_test_location.glob(pattern):
                    file_paths.append(file)

        file_paths = sorted(file_paths)

        if len(file_paths) == 0:
            print(f"No assembly test files found with the name '{test_name}'")
            return []

        print(f"Found {len(file_paths)} assembly test files based on the search term '{test_name}':")
        [print(f"{file}") for file in file_paths]

        parts_nr_regex = r"_(\d+).S"

        asm_files = [AsmFile(function_name, file.resolve(), cyclespy_files_root) for file in file_paths]

        for asm_file in asm_files:
            part_nr = re.findall(parts_nr_regex, str(asm_file.get_file_path()))
            if len(part_nr) > 0:
                asm_file.set_part_nr(int(part_nr[0]))

        return asm_files


class AsmFileCreator:
    test_name = ""
    output_file: AsmFile = None  # output file?
    asm_list: list = []
    cyclespy_files_root: Path = Path("./cyclespy_files")

    # -1 if it is the only part, otherwise this value will indicate the part number from 0 to N
    part_nr: int = -1

    def __init__(self, test_name: str, asm_list: list,
                 cyclespy_files_root: Path = Path("./cyclespy_files")) -> None:

        self.cyclespy_files_root = cyclespy_files_root.resolve()
        self.test_name = test_name
        self.asm_list = asm_list

    def create_file(self,
                    function_name: str,
                    template_name: str = "template-basic.S",
                    template_path: Path = Path("./asm/templates"),
                    output_path: Path = Path("./asm/tests"),
                    use_group_dir_for_parts=True) -> AsmFile:

        prev_cwd = Path.cwd()
        os.chdir(self.cyclespy_files_root)

        file_name = Path(self.test_name).with_suffix("")

        if self.part_nr > -1:
            file_name = f"{file_name}_{self.part_nr}"
            if use_group_dir_for_parts:
                group_dir = Path(self.cyclespy_files_root / output_path / self.test_name)
                if not group_dir.is_dir():
                    os.mkdir(group_dir)
                output_path = group_dir

        resulting_output_path = asm_file_creator.create_asm_file(file_name, self.asm_list,
                                                                 function_name=function_name,
                                                                 template_path=template_path,
                                                                 template_file_name=template_name,
                                                                 output_path=output_path,
                                                                 cyclespy_root=self.cyclespy_files_root)

        self.output_file = AsmFile(function_name, resulting_output_path[0], self.cyclespy_files_root)

        os.chdir(prev_cwd)

        return self.output_file

    def split_in_parts(self, nr_of_parts: int, overlap_ins=False) -> list[AsmFileCreator]:

        if nr_of_parts < 2:
            raise ValueError("Number of parts must be greater than 1")

        parts_size = math.ceil(len(self.asm_list) / nr_of_parts)
        parts_list = []

        for part_nr in range(nr_of_parts):
            # Split the instruction list to different parts.
            # It will include the first instruction of the next part so every combination gets tested
            part_content = self.asm_list[parts_size * part_nr: (parts_size * (part_nr + 1)) + (1 if overlap_ins else 0)]
            parts_list.append(part_content)

        # Add the last instruction before the first instruction, so the last+first instruction combination will
        # also be included
        if overlap_ins:
            parts_list[0].insert(0, self.asm_list[-1])

        parts_obj = []

        for i in range(nr_of_parts):
            copied = copy.copy(self)  # Be careful here as it is no deepcopy
            copied.asm_list = parts_list[i]
            copied.part_nr = i
            copied.output_path = None
            parts_obj.append(copied)

        return parts_obj

    def save(self, output_path: Path = Path("./asm/saved_asm")) -> AsmFileCreator:

        prev_cwd = Path.cwd()
        os.chdir(self.cyclespy_files_root)

        content = {
            "test_name": self.test_name,
            "asm_list": self.asm_list,
        }

        with open(Path(output_path / self.test_name).with_suffix(".json"), "w") as savefile:
            json.dump(content, savefile)

        os.chdir(prev_cwd)
        return self

    @staticmethod
    def restore(test_name: str,
                saved_path: Path = Path("./asm/saved_asm"),
                cyclespy_files_root=Path("./cyclespy_files")) -> AsmFileCreator:

        old_cwd = os.getcwd()
        os.chdir(cyclespy_files_root.resolve())

        saved_test_location = Path(saved_path / test_name).with_suffix(".json")

        if not saved_test_location.exists():
            raise FileNotFoundError(f"Cannot restore file from {saved_test_location} as it is not found")

        with open(saved_test_location, "r") as savefile:
            content = json.load(savefile)

        asm_creator = AsmFileCreator(content['test_name'], content["asm_list"], cyclespy_files_root)
        print(f"Restored {content['test_name']} from {saved_test_location}")

        os.chdir(old_cwd)
        return asm_creator
