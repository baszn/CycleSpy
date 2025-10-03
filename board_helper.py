import os

import pyocd.core.session
from pyocd.core.memory_map import MemoryType
from pyocd.flash.file_programmer import FileProgrammer
from pyocd.core.helpers import ConnectHelper
from typing import Optional, Mapping, Any
from pyocd.core.session import Session
from pathlib import Path

# Some (non-complete) list of boards that are supported
default_boards: list[str] = ["Generic", "LPC18S37", "LPC1768", "STM32F100RB", "STM32F407VGTx", "STM32F407IGTx",
                             "STM32F401CCUx"]


def board_picker(choice_override=None):
    if choice_override:
        return default_boards[choice_override]

    for index, board in enumerate(default_boards):
        print(f"{index} : {board}")

    choice: int = -1

    while choice not in range(len(default_boards)):
        try:
            choice = int(input("Choose board number: "))
            if choice not in range(len(default_boards)):
                print("Invalid number, please try again")
        except ValueError:
            print("Input was not a (valid) number, please try again")

    if default_boards[int(choice)] == "Generic":  # Generic is chosen
        print("Generic boards can cause unexpected problems, try to install the device using 'pyocd pack install'.")
        return None

    return default_boards[int(choice)]


def set_board_selection_options(selection_list: list[str], append=False):
    global default_boards
    if len(selection_list) < 1:
        raise Exception("Board selection list cannot be empty!")

    if append:
        new_items = [x for x in selection_list if x not in default_boards]
        default_boards += new_items
        return

    default_boards = selection_list


def detect_probe_and_board():
    probe = ConnectHelper.choose_probe()
    board = probe.associated_board_info

    # Unfortunately it's not possible to request extra information about the board without starting a session
    # board = probe.create_associated_board()
    # target_type = board.target_type
    # boot_memory = board.target.memory_map.get_boot_memory().start

    if board is None:
        print("Target board cannot be automatically detected. Choose a target below:")
        return board_picker()

    # print(f"probe: {probe}, Name: {name}, Target:{target}")
    print(f"The target {board.target} has been automatically detected")
    return board.target


def program_elf_file(elf_file: Path, session: pyocd.core.session):
    if not session:
        raise Exception("Session needs to be started before programming ELF file")

    if not elf_file.is_file():
        raise FileNotFoundError(f"The ELF file {elf_file} cannot be found, did it compile correctly?")

    # Load firmware into device.
    print(f"Trying to flash {elf_file} to device...")
    FileProgrammer(session).program(str(elf_file.resolve()), file_format="elf")


def session_with_chosen_probe(blocking: bool = True,
                              return_first: bool = False,
                              unique_id: Optional[str] = None,
                              auto_open: bool = True,
                              add_targets: list[str] = default_boards,
                              options: Optional[Mapping[str, Any]] = None, **kwargs) -> Optional[Session]:
    # if no target_override is given, check if the target is auto-detected, otherwise ask for a target
    set_board_selection_options(add_targets, append=True)

    if "target_override" not in kwargs:
        selected_board = detect_probe_and_board()
        if selected_board:
            kwargs["target_override"] = selected_board

    return ConnectHelper.session_with_chosen_probe(blocking, return_first, unique_id, auto_open, options, **kwargs)


def get_boot_memory_location(session: Session) -> int:
    return session.target.memory_map.get_boot_memory().start


def get_ram_start_location(session: Session) -> int:
    return session.target.memory_map.get_default_region_of_type(MemoryType.RAM).start


def get_target_name(session: Session) -> str:
    # print(f"target type {session.board.target_type}, name: {session.board.name} ")
    return session.board.target_type


def find_elf_files_by_name(file_name: str, device: str, search_in_build: bool = True,
                           cyclespy_files_root: Path = Path("./cyclespy_files")) -> list[Path]:
    prev_cwd = Path.cwd()
    os.chdir(cyclespy_files_root)

    prebuild_path = Path(f"./pre-build/{device}")
    build_path = Path(f"./builds/{device}")

    file_paths = []

    search_patterns = [
        Path(file_name).with_suffix(".elf").name,
        Path(file_name).with_suffix('').name + "_*.elf"
    ]

    for pattern in search_patterns:
        if prebuild_path.is_dir():
            for file in prebuild_path.glob(pattern):
                file_paths.append(file)

        if search_in_build and build_path.is_dir():
            for file in build_path.glob(pattern):
                file_paths.append(file)

    file_paths = sorted(file_paths)

    print(f"Found {len(file_paths)} files:")
    [print(f"{file}") for file in file_paths]

    os.chdir(prev_cwd)
    return file_paths
