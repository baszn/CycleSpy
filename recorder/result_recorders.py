import csv
from typing import TextIO
from cyclespy.recorder import Recorder
from pathlib import Path
from pyocd.core import session
from cyclespy import board_helper
import os
from cyclespy.recorder import RecordMode


class CsvResultRecorder(Recorder):

    def __init__(self, session: session, target_elf: Path,
                 breakpoint_symbol: str, cyclespy_files_root: Path = Path("./cyclespy_files")):

        super().__init__(session, target_elf, breakpoint_symbol)

        self.target_name = board_helper.get_target_name(session)
        self.csv_filename = Path(target_elf.stem).with_suffix(".csv")
        self.results_dir = Path(cyclespy_files_root / "results" / self.target_name)

    def record(self, record_method: RecordMode = RecordMode.LOOP):

        open_files: list[TextIO] = []
        try:
            if not self.results_dir.is_dir():
                os.mkdir(self.results_dir)

            if record_method == RecordMode.LOOP:
                csv_writer, file = self.__create_csv_file()
                open_files.append(file)
                for result, record_method_result in super().record(record_method):
                    csv_writer.writerow(result)

            if record_method == RecordMode.SIMPLE:
                csv_writer, file = self.__create_csv_file(filename_suffix="_simple")
                open_files.append(file)
                for result, record_method_result in super().record(record_method):
                    csv_writer.writerow(result)

            if record_method == RecordMode.SIMPLEANDLOOP:
                csv_writer_loop, file_loop = self.__create_csv_file()
                csv_writer_simple, file_simple = self.__create_csv_file(filename_suffix="_simple")
                open_files.append(file_simple)
                open_files.append(file_loop)
                for result, record_method_result in super().record(record_method):
                    if record_method_result == RecordMode.LOOP:
                        csv_writer_loop.writerow(result)
                    elif record_method_result == RecordMode.SIMPLE:
                        csv_writer_simple.writerow(result)
                    else:
                        raise ValueError(f"Unknown record method given with the result: {record_method_result}")
        finally:
            for file in open_files:
                file.close()

    def __create_csv_file(self, filename_suffix: str = "") -> tuple[csv.DictWriter, TextIO]:
        file = open(self.results_dir / Path(self.csv_filename.stem + filename_suffix).with_suffix(".csv"), 'w')
        field_names = self.get_recorded_field_names()
        csv_writer = csv.DictWriter(file, fieldnames=field_names)
        csv_writer.writeheader()
        return csv_writer, file
