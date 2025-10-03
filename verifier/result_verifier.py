import pandas as pd
from pathlib import Path
from cyclespy.verifier import RuleSet
from cyclespy.verifier import verify_results


class ResultVerifier(object):

    def __init__(self, results_dataframe: pd.DataFrame, is_enriched=False):
        self.results = results_dataframe
        self.enriched = is_enriched

    def verify_results(self, ruleset: RuleSet) -> pd.DataFrame:
        if not self.enriched:
            raise Exception("Results needs to be enriched before verification can take place")

        self.results = ruleset.create_expected_cycle_column(self.results)

        return self.results

    def enrich_results(self) -> pd.DataFrame:
        if not self.enriched:
            self.results = verify_results.create_extra_columns(self.results)
            self.enriched = True
        else:
            print("Results already enriched, skipping enrichment")

        return self.results

    def print_results(self) -> tuple[int, int]:
        if self.enriched:

            df_test_mem = self.results[self.results['memory_ins']]  # Only select memory related instructions

            ins_count = df_test_mem['holds_to_spec'].size
            ins_to_spec = df_test_mem[df_test_mem['holds_to_spec']]['holds_to_spec'].size

            percentage = ins_to_spec / ins_count

            print(f"Test result: {round(percentage * 100, 2)}%, from the {ins_count} memory instructions passes {ins_to_spec}")
            return int(ins_count), int(ins_to_spec)
        else:
            print("Results need to be enriched and verified before the results can be printed")
            return 0, 0

    @staticmethod
    def load_csv(csv_path: Path) -> "ResultVerifier":
        results = pd.read_csv(csv_path)
        return ResultVerifier(results)

    @staticmethod
    def load_csv_from_results_directory(test_name: str,
                                        target_name: str, part_nr=-1,
                                        cyclespy_files_root: Path = Path("./cyclespy_files")) -> "ResultVerifier":

        test_name = Path(test_name).with_suffix("")
        if part_nr < 0:
            csv_path = Path(cyclespy_files_root / "results" / target_name / test_name).with_suffix(".csv")
        else:
            csv_path = (Path(cyclespy_files_root / "results" / target_name)
                        .joinpath(str(test_name) + f"_{part_nr}").with_suffix(".csv"))

        return ResultVerifier.load_csv(csv_path)
