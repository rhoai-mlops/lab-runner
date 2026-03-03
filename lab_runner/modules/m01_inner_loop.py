"""Module 1: When the Music Starts (Inner Loop) — Data exploration + model serving."""

from lab_runner.config import Config
from lab_runner.defaults import (
    HITMUSIC_WB_IMAGE,
    inference_service_yaml,
    serving_runtime_yaml,
)
from lab_runner.modules.base import Module
from lab_runner.steps.base import Step
from lab_runner.steps.git_step import (
    CloneInsideWorkbenchStep,
    SetGitConfigInWorkbenchStep,
)
from lab_runner.steps.kube_step import (
    ApplyManifestStep,
    CreateNotebookCRStep,
    OcLoginStep,
    WaitForReadyStep,
)
from lab_runner.steps.notebook_step import ExecuteNotebookStep
from lab_runner.steps.verify_step import CheckRouteAccessibleStep


class InnerLoopModule(Module):
    @property
    def id(self) -> int:
        return 1

    @property
    def name(self) -> str:
        return "When the Music Starts"

    @property
    def dependencies(self) -> list[int]:
        return []

    def get_steps(self, config: Config) -> list[Step]:
        ns = config.namespace
        wb_label = config.hitmusic_wb_label
        wb_name = f"{config.username}-hitmusic-wb"

        return [
            OcLoginStep(),
            CreateNotebookCRStep(
                namespace=ns,
                name=wb_name,
                image=HITMUSIC_WB_IMAGE,
                storage_size="20Gi",
                description="Create hitmusic workbench",
            ),
            WaitForReadyStep(
                label=wb_label,
                namespace=ns,
                timeout=300,
                description="Wait for hitmusic workbench ready",
            ),
            SetGitConfigInWorkbenchStep(
                namespace=ns,
                pod_label=wb_label,
            ),
            CloneInsideWorkbenchStep(
                repos=[(config.jukebox_repo_url, "jukebox")],
                namespace=ns,
                pod_label=wb_label,
                description="Clone jukebox repo in workbench",
            ),
            ExecuteNotebookStep(
                notebook_path="jukebox/1-data_exploration/1-data_exploration.ipynb",
                namespace=ns,
                pod_label=wb_label,
                description="Run data exploration notebook",
            ),
            ExecuteNotebookStep(
                notebook_path="jukebox/2-dev_datascience/1-experiment_train.ipynb",
                namespace=ns,
                pod_label=wb_label,
                description="Run experiment & train notebook",
            ),
            ExecuteNotebookStep(
                notebook_path="jukebox/2-dev_datascience/2-save_model.ipynb",
                namespace=ns,
                pod_label=wb_label,
                replacements={
                    "<USER_NAME>": config.username,
                    "<CLUSTER_DOMAIN>": config.cluster_domain,
                },
                description="Run save model notebook",
            ),
            ApplyManifestStep(
                manifest=serving_runtime_yaml(ns),
                namespace=ns,
                resource_type="servingruntime",
                resource_name="jukebox-ovms",
                description="Create OpenVINO ServingRuntime",
            ),
            ApplyManifestStep(
                manifest=inference_service_yaml(ns, config.username),
                namespace=ns,
                resource_type="inferenceservice",
                resource_name="jukebox",
                description="Create jukebox InferenceService",
            ),
            WaitForReadyStep(
                label="serving.kserve.io/inferenceservice=jukebox",
                namespace=ns,
                timeout=300,
                description="Wait for jukebox model serving ready",
            ),
            ExecuteNotebookStep(
                notebook_path="jukebox/2-dev_datascience/3-request_model.ipynb",
                namespace=ns,
                pod_label=wb_label,
                replacements={
                    '<paste-the-link-here>': config.route_url("jukebox"),
                    'ENTER-YOUR-INFERENCE-ENDPOINT': config.route_url("jukebox"),
                },
                description="Run request model notebook",
            ),
            CheckRouteAccessibleStep(
                url=config.route_url("jukebox"),
                description="Verify jukebox model endpoint accessible",
            ),
        ]
