"""Module 4: The Sound Check (Monitoring) — TrustyAI, Grafana, alerting."""

from lab_runner.config import Config
from lab_runner.defaults import (
    alerting_config_yaml,
    ct_pipeline_config_yaml,
    grafana_config_yaml,
    trustyai_config_yaml,
)
from lab_runner.modules.base import Module
from lab_runner.steps.base import Step
from lab_runner.steps.git_step import CloneAndModifyStep, MergeAndModifyStep
from lab_runner.steps.kube_step import WaitForArgoCDAppsStep
from lab_runner.steps.notebook_step import ExecuteNotebookStep
from lab_runner.steps.verify_step import CheckRouteAccessibleStep


class MonitoringModule(Module):
    @property
    def id(self) -> int:
        return 4

    @property
    def name(self) -> str:
        return "The Sound Check"

    @property
    def dependencies(self) -> list[int]:
        return [3]

    def get_steps(self, config: Config) -> list[Step]:
        ns = config.namespace
        toolings_ns = config.toolings_namespace
        wb_label = config.hitmusic_wb_label
        infer_url = config.route_url("jukebox", config.test_namespace)

        return [
            # Grafana
            CloneAndModifyStep(
                repo_url=config.gitops_repo_url,
                modifications={
                    "toolings/grafana/config.yaml": grafana_config_yaml(),
                },
                commit_message="Add grafana config",
                verify_repo="mlops-gitops",
                verify_file="toolings/grafana/config.yaml",
                description="Push grafana config",
            ),
            WaitForArgoCDAppsStep(
                app_names=["grafana"],
                namespace=toolings_ns,
                timeout=300,
                description="Wait for grafana app",
            ),
            CheckRouteAccessibleStep(
                url=config.route_url("grafana", toolings_ns),
                description="Verify grafana route accessible",
            ),

            # TrustyAI test + prod
            CloneAndModifyStep(
                repo_url=config.gitops_repo_url,
                modifications={
                    "model-deployments/test/trustyai/config.yaml": trustyai_config_yaml(),
                    "model-deployments/prod/trustyai/config.yaml": trustyai_config_yaml(),
                },
                commit_message="Add trustyai configs for test and prod",
                verify_repo="mlops-gitops",
                verify_file="model-deployments/test/trustyai/config.yaml",
                description="Push trustyai test + prod configs",
            ),
            WaitForArgoCDAppsStep(
                app_names=["trustyai-test", "trustyai-prod"],
                namespace=toolings_ns,
                timeout=300,
                description="Wait for trustyai apps",
            ),

            # TrustyAI setup notebook
            ExecuteNotebookStep(
                notebook_path="jukebox/4-metrics/1-trustyai_setup.ipynb",
                namespace=ns,
                pod_label=wb_label,
                replacements={
                    'ENTER-YOUR-INFERENCE-ENDPOINT': infer_url,
                    'ENTER-YOUR-TOKEN': '',
                    'ENTER-YOUR-MODEL-VERSION': '1',
                    'ENTER-YOUR-CLUSTER-DOMAIN': config.cluster_domain,
                    'cluster_domain = "ENTER-YOUR-CLUSTER-DOMAIN"': f'cluster_domain = "{config.cluster_domain}"',
                    'token = "ENTER-YOUR-TOKEN"': 'token = ""',
                    'token = "ENTER-USER-TOKEN"': 'token = ""',
                },
                timeout=300,
                description="Run TrustyAI setup notebook",
            ),

            # Drift notebook
            ExecuteNotebookStep(
                notebook_path="jukebox/4-metrics/2-introducing_drift.ipynb",
                namespace=ns,
                pod_label=wb_label,
                replacements={
                    'ENTER-YOUR-INFERENCE-ENDPOINT': infer_url,
                    '<paste-the-link-here>': infer_url,
                },
                timeout=300,
                description="Run introducing drift notebook",
            ),

            # Update grafana with trustyai dashboards
            CloneAndModifyStep(
                repo_url=config.gitops_repo_url,
                modifications={
                    "toolings/grafana/config.yaml": grafana_config_yaml(include_trusty=True),
                },
                commit_message="Update grafana with TrustyAI dashboards",
                verify_repo="mlops-gitops",
                verify_file="toolings/grafana/config.yaml",
                verify_content="trustyai",
                description="Update grafana config with TrustyAI",
            ),

            # Alerting test + prod
            CloneAndModifyStep(
                repo_url=config.gitops_repo_url,
                modifications={
                    "model-deployments/test/alerting/config.yaml": alerting_config_yaml(config.username, config.cluster_domain),
                    "model-deployments/prod/alerting/config.yaml": alerting_config_yaml(config.username, config.cluster_domain),
                },
                commit_message="Add alerting configs for test and prod",
                verify_repo="mlops-gitops",
                verify_file="model-deployments/test/alerting/config.yaml",
                description="Push alerting test + prod configs",
            ),
            WaitForArgoCDAppsStep(
                app_names=["alerting-test", "alerting-prod"],
                namespace=toolings_ns,
                timeout=300,
                description="Wait for alerting apps",
            ),

            # Update CT pipeline: add alert_trigger
            MergeAndModifyStep(
                repo_url=config.gitops_repo_url,
                file_path="toolings/ct-pipeline/config.yaml",
                updater=lambda existing: ct_pipeline_config_yaml(
                    config.username, config.cluster_domain, config.git_server,
                    alert_trigger=True,
                ),
                commit_message="Update CT pipeline: add alert_trigger",
                verify_repo="mlops-gitops",
                verify_content="alert_trigger",
                description="Update CT pipeline with alert_trigger",
            ),
        ]
