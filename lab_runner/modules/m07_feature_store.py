"""Module 7: The Feature Playlist (Feature Store) — Feast feature store."""

from lab_runner.config import Config
from lab_runner.defaults import (
    ct_pipeline_config_yaml,
    feast_database_config_yaml,
    feast_server_config_yaml,
    feast_ui_config_yaml,
    jukebox_ui_feast_test_config_yaml,
    model_transformer_feast_test_config_yaml,
)
from lab_runner.modules.base import Module
from lab_runner.steps.base import Step
from lab_runner.steps.git_step import CloneAndModifyStep, MergeAndModifyStep
from lab_runner.steps.kube_step import WaitForArgoCDAppsStep
from lab_runner.steps.notebook_step import ExecuteNotebookStep, PatchWorkbenchResourcesStep


class FeatureStoreModule(Module):
    @property
    def id(self) -> int:
        return 7

    @property
    def name(self) -> str:
        return "The Feature Playlist"

    @property
    def dependencies(self) -> list[int]:
        return [5]

    def get_steps(self, config: Config) -> list[Step]:
        ns = config.namespace
        toolings_ns = config.toolings_namespace
        wb_label = config.hitmusic_wb_label
        wb_name = f"{config.username}-hitmusic-wb"
        infer_url = config.route_url("jukebox", config.test_namespace)

        return [
            # Patch workbench resources if needed
            PatchWorkbenchResourcesStep(
                notebook_name=wb_name,
                namespace=ns,
                cpu="4",
                memory="8Gi",
                description="Increase hitmusic workbench resources for Feast",
            ),

            # Feast notebooks
            ExecuteNotebookStep(
                notebook_path="jukebox/7-feature_store/1-setup_feast.ipynb",
                namespace=ns,
                pod_label=wb_label,
                replacements={
                    '<USER_NAME>': config.username,
                    '<CLUSTER_DOMAIN>': config.cluster_domain,
                    '<GIT_SERVER>': config.git_server,
                },
                timeout=600,
                description="Run Feast setup notebook",
            ),
            ExecuteNotebookStep(
                notebook_path="jukebox/7-feature_store/2-test_load_historical_features.ipynb",
                namespace=ns,
                pod_label=wb_label,
                timeout=300,
                description="Run Feast historical features notebook",
            ),
            ExecuteNotebookStep(
                notebook_path="jukebox/7-feature_store/3-test_load_online_features.ipynb",
                namespace=ns,
                pod_label=wb_label,
                timeout=300,
                description="Run Feast online features notebook",
            ),
            ExecuteNotebookStep(
                notebook_path="jukebox/7-feature_store/4-request_feast_model.ipynb",
                namespace=ns,
                pod_label=wb_label,
                replacements={
                    'ENTER-YOUR-INFERENCE-ENDPOINT': infer_url,
                    '<paste-the-link-here>': infer_url,
                },
                timeout=300,
                description="Run Feast model request notebook",
            ),

            # Feast database
            CloneAndModifyStep(
                repo_url=config.gitops_repo_url,
                modifications={
                    "toolings/feast-database/config.yaml": feast_database_config_yaml(config.username, config.git_server),
                },
                commit_message="Add feast-database config",
                verify_repo="mlops-gitops",
                verify_file="toolings/feast-database/config.yaml",
                description="Push feast-database config",
            ),
            WaitForArgoCDAppsStep(
                app_names=["feast-database"],
                namespace=toolings_ns,
                timeout=300,
                description="Wait for feast-database app",
            ),

            # Feast server + UI
            CloneAndModifyStep(
                repo_url=config.gitops_repo_url,
                modifications={
                    "toolings/feast-server/config.yaml": feast_server_config_yaml(),
                    "toolings/feast-ui/config.yaml": feast_ui_config_yaml(),
                },
                commit_message="Add feast-server and feast-ui configs",
                verify_repo="mlops-gitops",
                verify_file="toolings/feast-server/config.yaml",
                description="Push feast-server + feast-ui configs",
            ),
            WaitForArgoCDAppsStep(
                app_names=["feast-server", "feast-ui"],
                namespace=toolings_ns,
                timeout=300,
                description="Wait for feast-server, feast-ui apps",
            ),

            # Update test model to feast variant
            CloneAndModifyStep(
                repo_url=config.gitops_repo_url,
                modifications={
                    "model-deployments/test/jukebox/config.yaml": model_transformer_feast_test_config_yaml(),
                },
                commit_message="Update test jukebox to music-transformer-with-feast",
                verify_repo="mlops-gitops",
                verify_file="model-deployments/test/jukebox/config.yaml",
                verify_content="feast",
                description="Update test model to feast variant",
            ),

            # Update test UI to feast variant
            CloneAndModifyStep(
                repo_url=config.gitops_repo_url,
                modifications={
                    "model-deployments/test/jukebox-ui/config.yaml": jukebox_ui_feast_test_config_yaml(config.username, config.cluster_domain),
                },
                commit_message="Update test jukebox-ui to feast variant",
                verify_repo="mlops-gitops",
                verify_file="model-deployments/test/jukebox-ui/config.yaml",
                verify_content="feast",
                description="Update test UI to feast variant",
            ),
            WaitForArgoCDAppsStep(
                app_names=["jukebox-test", "jukebox-ui-test"],
                namespace=toolings_ns,
                timeout=600,
                description="Wait for feast redeployment",
            ),

            # Update CT pipeline: add apply_feature_changes
            MergeAndModifyStep(
                repo_url=config.gitops_repo_url,
                file_path="toolings/ct-pipeline/config.yaml",
                updater=lambda existing: ct_pipeline_config_yaml(
                    config.username, config.cluster_domain, config.git_server,
                    apply_feature_changes=True,
                ),
                commit_message="Update CT pipeline: add apply_feature_changes",
                verify_repo="mlops-gitops",
                verify_content="apply_feature_changes",
                description="Update CT pipeline with apply_feature_changes",
            ),
        ]
