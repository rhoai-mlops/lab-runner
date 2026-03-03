"""Module 5: The Data Tracks (Data Versioning) — DVC data versioning."""

from lab_runner.config import Config
from lab_runner.defaults import minio_with_data_config_yaml
from lab_runner.modules.base import Module
from lab_runner.steps.base import Step
from lab_runner.steps.git_step import CloneAndModifyStep
from lab_runner.steps.kube_step import WaitForArgoCDAppsStep
from lab_runner.steps.notebook_step import ExecuteNotebookStep


class DataVersioningModule(Module):
    @property
    def id(self) -> int:
        return 5

    @property
    def name(self) -> str:
        return "The Data Tracks"

    @property
    def dependencies(self) -> list[int]:
        return [3]

    def get_steps(self, config: Config) -> list[Step]:
        ns = config.namespace
        toolings_ns = config.toolings_namespace
        wb_label = config.hitmusic_wb_label

        return [
            # Run data pipeline to upload data to S3
            ExecuteNotebookStep(
                notebook_path="jukebox/5-data-versioning/1-data_pipeline_url_to_s3.py",
                namespace=ns,
                pod_label=wb_label,
                replacements={
                    'USER = ""': f'USER = "{config.username}"',
                    'CLUSTER_DOMAIN = ""': f'CLUSTER_DOMAIN = "{config.cluster_domain}"',
                },
                timeout=600,
                description="Run data pipeline to S3",
            ),

            # DVC track remote data
            ExecuteNotebookStep(
                notebook_path="jukebox/5-data-versioning/2-dvc-s3-track-remote-data.ipynb",
                namespace=ns,
                pod_label=wb_label,
                replacements={
                    '<USER_NAME>': config.username,
                    '<CLUSTER_DOMAIN>': config.cluster_domain,
                },
                timeout=300,
                description="Run DVC track remote data notebook",
            ),

            # DVC see change
            ExecuteNotebookStep(
                notebook_path="jukebox/5-data-versioning/3-dvc-s3-see-change.ipynb",
                namespace=ns,
                pod_label=wb_label,
                replacements={
                    '<USER_NAME>': config.username,
                    '<CLUSTER_DOMAIN>': config.cluster_domain,
                },
                timeout=300,
                description="Run DVC see change notebook",
            ),

            # Update minio config with data + data-cache buckets
            CloneAndModifyStep(
                repo_url=config.gitops_repo_url,
                modifications={
                    "toolings/minio/config.yaml": minio_with_data_config_yaml(),
                },
                commit_message="Update minio: add data and data-cache buckets",
                verify_repo="mlops-gitops",
                verify_file="toolings/minio/config.yaml",
                verify_content="data-cache",
                description="Update minio config with data buckets",
            ),
            WaitForArgoCDAppsStep(
                app_names=["minio"],
                namespace=toolings_ns,
                timeout=300,
                description="Wait for minio sync with data buckets",
            ),
        ]
