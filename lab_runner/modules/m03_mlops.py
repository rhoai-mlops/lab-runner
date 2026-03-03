"""Module 3: From Studio to Stage (MLOps) — GitOps, ArgoCD, CT pipeline."""

from lab_runner.config import Config
from lab_runner.defaults import (
    MLOPS_WB_IMAGE,
    appset_prod_yaml,
    appset_test_yaml,
    appset_toolings_yaml,
    bootstrap_config_yaml,
    ct_pipeline_config_yaml,
    dspa_config_yaml,
    jukebox_ui_prod_config_yaml,
    jukebox_ui_test_config_yaml,
    minio_config_yaml,
    model_prod_config_yaml,
    model_registry_config_yaml,
    model_test_config_yaml,
    post_deployment_config_yaml,
)
from lab_runner.modules.base import Module
from lab_runner.steps.base import Step
from lab_runner.steps.git_step import (
    CloneAndModifyStep,
    CloneInsideWorkbenchStep,
    SetGitConfigInWorkbenchStep,
)
from lab_runner.steps.kube_step import (
    ApplyManifestStep,
    CreateNotebookCRStep,
    WaitForArgoCDAppsStep,
    WaitForReadyStep,
)
from lab_runner.steps.verify_step import CheckRouteAccessibleStep
from lab_runner.steps.webhook_step import CreateGiteaWebhookStep


class MLOpsModule(Module):
    @property
    def id(self) -> int:
        return 3

    @property
    def name(self) -> str:
        return "From Studio to Stage"

    @property
    def dependencies(self) -> list[int]:
        return [2]

    def get_steps(self, config: Config) -> list[Step]:
        ns = config.namespace
        toolings_ns = config.toolings_namespace
        wb_name = f"{config.username}-mlops-toolings"
        mlops_wb_label = config.mlops_wb_label

        el_ct_url = f"http://el-ct-pipeline-event-listener.{toolings_ns}.svc.cluster.local:8080"
        el_post_url = f"http://el-post-deployment-event-listener.{toolings_ns}.svc.cluster.local:8080"
        argocd_webhook_url = f"{config.argocd_url}/api/webhook"

        return [
            # Create and wait for mlops-toolings workbench
            CreateNotebookCRStep(
                namespace=ns,
                name=wb_name,
                image=MLOPS_WB_IMAGE,
                storage_size="20Gi",
                description="Create mlops-toolings workbench",
            ),
            WaitForReadyStep(
                label=mlops_wb_label,
                namespace=ns,
                timeout=300,
                description="Wait for mlops-toolings workbench ready",
            ),
            SetGitConfigInWorkbenchStep(
                namespace=ns,
                pod_label=mlops_wb_label,
            ),
            CloneInsideWorkbenchStep(
                repos=[
                    (config.gitops_repo_url, "mlops-gitops"),
                    (config.helmcharts_repo_url, "mlops-helmcharts"),
                ],
                namespace=ns,
                pod_label=mlops_wb_label,
                description="Clone gitops & helmcharts in mlops workbench",
            ),

            # Apply toolings ApplicationSet
            CloneAndModifyStep(
                repo_url=config.gitops_repo_url,
                modifications={
                    "argocd/appset-toolings.yaml": appset_toolings_yaml(config.username, config.cluster_domain),
                },
                commit_message="Add toolings ApplicationSet",
                verify_repo="mlops-gitops",
                verify_file="argocd/appset-toolings.yaml",
                description="Push toolings ApplicationSet to gitops",
            ),
            ApplyManifestStep(
                manifest=appset_toolings_yaml(config.username, config.cluster_domain),
                namespace=toolings_ns,
                resource_type="applicationset",
                resource_name="mlops-toolings-appset",
                description="Apply toolings ApplicationSet",
            ),

            # Bootstrap + MinIO
            CloneAndModifyStep(
                repo_url=config.gitops_repo_url,
                modifications={
                    "toolings/bootstrap/config.yaml": bootstrap_config_yaml(config.username),
                    "toolings/minio/config.yaml": minio_config_yaml(),
                },
                commit_message="Add bootstrap and minio configs",
                verify_repo="mlops-gitops",
                verify_file="toolings/bootstrap/config.yaml",
                description="Push bootstrap + minio configs",
            ),
            WaitForArgoCDAppsStep(
                app_names=["bootstrap", "minio"],
                namespace=toolings_ns,
                timeout=300,
                description="Wait for bootstrap, minio apps",
            ),

            # Model Registry + DSPA
            CloneAndModifyStep(
                repo_url=config.gitops_repo_url,
                modifications={
                    "toolings/model-registry/config.yaml": model_registry_config_yaml(),
                    "toolings/dspa/config.yaml": dspa_config_yaml(),
                },
                commit_message="Add model-registry and dspa configs",
                verify_repo="mlops-gitops",
                verify_file="toolings/model-registry/config.yaml",
                description="Push model-registry + dspa configs",
            ),
            WaitForArgoCDAppsStep(
                app_names=["model-registry", "dspa"],
                namespace=toolings_ns,
                timeout=300,
                description="Wait for model-registry, dspa apps",
            ),

            # Test + Prod ApplicationSets
            ApplyManifestStep(
                manifest=appset_test_yaml(config.username, config.cluster_domain),
                namespace=toolings_ns,
                resource_type="applicationset",
                resource_name="jukebox-test-appset",
                description="Apply test ApplicationSet",
            ),
            ApplyManifestStep(
                manifest=appset_prod_yaml(config.username, config.cluster_domain),
                namespace=toolings_ns,
                resource_type="applicationset",
                resource_name="jukebox-prod-appset",
                description="Apply prod ApplicationSet",
            ),

            # Model deployments test + prod
            CloneAndModifyStep(
                repo_url=config.gitops_repo_url,
                modifications={
                    "model-deployments/test/jukebox/config.yaml": model_test_config_yaml(),
                    "model-deployments/prod/jukebox/config.yaml": model_prod_config_yaml(),
                },
                commit_message="Add jukebox model deployments for test and prod",
                verify_repo="mlops-gitops",
                verify_file="model-deployments/test/jukebox/config.yaml",
                description="Push jukebox model test + prod configs",
            ),

            # UI deployments test + prod
            CloneAndModifyStep(
                repo_url=config.gitops_repo_url,
                modifications={
                    "model-deployments/test/jukebox-ui/config.yaml": jukebox_ui_test_config_yaml(config.username, config.cluster_domain),
                    "model-deployments/prod/jukebox-ui/config.yaml": jukebox_ui_prod_config_yaml(config.username, config.cluster_domain),
                },
                commit_message="Add jukebox-ui deployments for test and prod",
                verify_repo="mlops-gitops",
                verify_file="model-deployments/test/jukebox-ui/config.yaml",
                description="Push jukebox-ui test + prod configs",
            ),
            WaitForArgoCDAppsStep(
                app_names=["jukebox-test", "jukebox-prod", "jukebox-ui-test", "jukebox-ui-prod"],
                namespace=toolings_ns,
                timeout=600,
                description="Wait for jukebox test/prod apps",
            ),

            # ArgoCD webhook
            CreateGiteaWebhookStep(
                repo_name="mlops-gitops",
                target_url=argocd_webhook_url,
                description="Create webhook: mlops-gitops -> ArgoCD",
            ),

            # Verify routes
            CheckRouteAccessibleStep(
                url=config.route_url("jukebox", config.test_namespace),
                description="Verify jukebox test model endpoint",
            ),
            CheckRouteAccessibleStep(
                url=config.route_url("jukebox-ui", config.test_namespace),
                description="Verify jukebox-ui test route",
            ),

            # CT Pipeline
            CloneAndModifyStep(
                repo_url=config.gitops_repo_url,
                modifications={
                    "toolings/ct-pipeline/config.yaml": ct_pipeline_config_yaml(
                        config.username, config.cluster_domain, config.git_server,
                    ),
                },
                commit_message="Add CT pipeline config",
                verify_repo="mlops-gitops",
                verify_file="toolings/ct-pipeline/config.yaml",
                description="Push CT pipeline config",
            ),
            WaitForArgoCDAppsStep(
                app_names=["ct-pipeline"],
                namespace=toolings_ns,
                timeout=300,
                description="Wait for ct-pipeline app",
            ),

            # Webhook: jukebox -> CT pipeline
            CreateGiteaWebhookStep(
                repo_name="jukebox",
                target_url=el_ct_url,
                description="Create webhook: jukebox -> CT pipeline",
            ),

            # Post-deployment pipeline
            CloneAndModifyStep(
                repo_url=config.gitops_repo_url,
                modifications={
                    "toolings/post-deployment-pipeline/config.yaml": post_deployment_config_yaml(),
                },
                commit_message="Add post-deployment pipeline config",
                verify_repo="mlops-gitops",
                verify_file="toolings/post-deployment-pipeline/config.yaml",
                description="Push post-deployment pipeline config",
            ),
            WaitForArgoCDAppsStep(
                app_names=["post-deployment-pipeline"],
                namespace=toolings_ns,
                timeout=300,
                description="Wait for post-deployment-pipeline app",
            ),

            # Webhook: mlops-gitops -> post-deployment pipeline
            CreateGiteaWebhookStep(
                repo_name="mlops-gitops",
                target_url=el_post_url,
                description="Create webhook: mlops-gitops -> post-deployment pipeline",
            ),
        ]
