"""Module 6: The Headliner (Advanced Deployments) — Autoscaling, canary, transformers."""

from lab_runner.config import Config
from lab_runner.defaults import (
    jukebox_ui_transformer_prod_config_yaml,
    jukebox_ui_transformer_test_config_yaml,
    model_transformer_autoscale_config_yaml,
    model_transformer_canary_config_yaml,
    model_transformer_prod_config_yaml,
    model_transformer_test_config_yaml,
)
from lab_runner.modules.base import Module
from lab_runner.steps.base import Step
from lab_runner.steps.git_step import CloneAndModifyStep
from lab_runner.steps.kube_step import WaitForArgoCDAppsStep
from lab_runner.steps.notebook_step import ExecuteNotebookStep
from lab_runner.steps.verify_step import CheckRouteAccessibleStep


class AdvancedDeploymentsModule(Module):
    @property
    def id(self) -> int:
        return 6

    @property
    def name(self) -> str:
        return "The Headliner"

    @property
    def dependencies(self) -> list[int]:
        return [3]

    def get_steps(self, config: Config) -> list[Step]:
        toolings_ns = config.toolings_namespace
        ns = config.namespace
        wb_label = config.hitmusic_wb_label
        infer_url = config.route_url("jukebox", config.test_namespace)

        return [
            # Update test model to music-transformer chart
            CloneAndModifyStep(
                repo_url=config.gitops_repo_url,
                modifications={
                    "model-deployments/test/jukebox/config.yaml": model_transformer_test_config_yaml(),
                },
                commit_message="Update test jukebox to music-transformer",
                verify_repo="mlops-gitops",
                verify_file="model-deployments/test/jukebox/config.yaml",
                verify_content="music-transformer",
                description="Update test model to transformer chart",
            ),

            # Update prod model
            CloneAndModifyStep(
                repo_url=config.gitops_repo_url,
                modifications={
                    "model-deployments/prod/jukebox/config.yaml": model_transformer_prod_config_yaml(),
                },
                commit_message="Update prod jukebox to music-transformer",
                verify_repo="mlops-gitops",
                verify_file="model-deployments/prod/jukebox/config.yaml",
                verify_content="music-transformer",
                description="Update prod model to transformer chart",
            ),

            # Update test/prod UI to transformer variant
            CloneAndModifyStep(
                repo_url=config.gitops_repo_url,
                modifications={
                    "model-deployments/test/jukebox-ui/config.yaml": jukebox_ui_transformer_test_config_yaml(config.username, config.cluster_domain),
                    "model-deployments/prod/jukebox-ui/config.yaml": jukebox_ui_transformer_prod_config_yaml(config.username, config.cluster_domain),
                },
                commit_message="Update jukebox-ui to transformer variant",
                verify_repo="mlops-gitops",
                verify_file="model-deployments/test/jukebox-ui/config.yaml",
                verify_content="transformer",
                description="Update test/prod UI to transformer variant",
            ),
            WaitForArgoCDAppsStep(
                app_names=["jukebox-test", "jukebox-prod", "jukebox-ui-test", "jukebox-ui-prod"],
                namespace=toolings_ns,
                timeout=600,
                description="Wait for redeployment with transformer",
            ),

            # Verify new model endpoint
            CheckRouteAccessibleStep(
                url=infer_url,
                description="Verify new transformer model endpoint",
            ),

            # Add autoscaling
            CloneAndModifyStep(
                repo_url=config.gitops_repo_url,
                modifications={
                    "model-deployments/test/jukebox/config.yaml": model_transformer_autoscale_config_yaml(),
                },
                commit_message="Enable autoscaling on test jukebox",
                verify_repo="mlops-gitops",
                verify_file="model-deployments/test/jukebox/config.yaml",
                verify_content="autoscaling",
                description="Enable autoscaling on test model",
            ),

            # Autoscale test notebook
            ExecuteNotebookStep(
                notebook_path="jukebox/6-advanced_deployments/1-test_autoscale.ipynb",
                namespace=ns,
                pod_label=wb_label,
                replacements={
                    'ENTER-YOUR-INFERENCE-ENDPOINT': infer_url,
                    '<paste-the-link-here>': infer_url,
                },
                timeout=300,
                description="Run autoscale test notebook",
            ),

            # Add canary config
            CloneAndModifyStep(
                repo_url=config.gitops_repo_url,
                modifications={
                    "model-deployments/test/jukebox/config.yaml": model_transformer_canary_config_yaml(),
                },
                commit_message="Enable canary deployment on test jukebox",
                verify_repo="mlops-gitops",
                verify_file="model-deployments/test/jukebox/config.yaml",
                verify_content="canary",
                description="Enable canary deployment on test model",
            ),
        ]
