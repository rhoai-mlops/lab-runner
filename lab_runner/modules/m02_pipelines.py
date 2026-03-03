"""Module 2: In the Rhythm of Data (Pipelines) — KFP training pipelines."""

from lab_runner.config import Config
from lab_runner.modules.base import Module
from lab_runner.steps.base import Step
from lab_runner.steps.notebook_step import ExecuteNotebookStep


class PipelinesModule(Module):
    @property
    def id(self) -> int:
        return 2

    @property
    def name(self) -> str:
        return "In the Rhythm of Data"

    @property
    def dependencies(self) -> list[int]:
        return [1]

    def get_steps(self, config: Config) -> list[Step]:
        ns = config.namespace
        wb_label = config.hitmusic_wb_label

        return [
            ExecuteNotebookStep(
                notebook_path="jukebox/3-prod_datascience/prod_train_save_pipeline.py",
                namespace=ns,
                pod_label=wb_label,
                replacements={
                    "<CLUSTER_DOMAIN>": config.cluster_domain,
                    'CLUSTER_DOMAIN = ""': f'CLUSTER_DOMAIN = "{config.cluster_domain}"',
                    'USER = ""': f'USER = "{config.username}"',
                },
                timeout=600,
                description="Run prod training pipeline",
            ),
        ]
