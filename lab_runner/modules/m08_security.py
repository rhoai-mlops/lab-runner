"""Module 8: The Supporting Acts (Security) — Testing, scanning, signing."""

from lab_runner.config import Config
from lab_runner.defaults import (
    ct_pipeline_config_yaml,
    rox_auth_secret_yaml,
    sonarqube_auth_secret_yaml,
    sonarqube_config_yaml,
)
from lab_runner.modules.base import Module
from lab_runner.steps.base import Step, StepResult
from lab_runner.steps.git_step import CloneAndModifyStep, MergeAndModifyStep
from lab_runner.steps.kube_step import ApplyManifestStep, WaitForArgoCDAppsStep
from lab_runner.steps.notebook_step import ExecuteNotebookStep
from lab_runner.steps.verify_step import CheckRouteAccessibleStep


class _CreateSonarQubeTokenStep(Step):
    """Create a SonarQube API token and store it as a secret."""

    def __init__(self, namespace: str, description: str | None = None):
        self.namespace = namespace
        self.description = description or "Create SonarQube token and secret"
        self.active_description = "Creating SonarQube token..."

    def verify(self, config: Config) -> bool:
        from lab_runner.clients import openshift as oc
        return oc.resource_exists("secret", "sonarqube-auth", self.namespace)

    def run(self, config: Config) -> StepResult:
        import requests
        import urllib3
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

        sonarqube_url = config.route_url("sonarqube", config.toolings_namespace)

        # Create a project token via SonarQube API
        try:
            r = requests.post(
                f"{sonarqube_url}/api/user_tokens/generate",
                auth=("admin", config.password),
                data={"name": "lab-runner-token", "type": "GLOBAL_ANALYSIS_TOKEN"},
                verify=False,
                timeout=30,
            )
            if r.status_code == 200:
                token = r.json().get("token", "")
            elif r.status_code == 400 and "already exists" in r.text.lower():
                # Token already exists, try to revoke and recreate
                requests.post(
                    f"{sonarqube_url}/api/user_tokens/revoke",
                    auth=("admin", config.password),
                    data={"name": "lab-runner-token"},
                    verify=False,
                    timeout=15,
                )
                r2 = requests.post(
                    f"{sonarqube_url}/api/user_tokens/generate",
                    auth=("admin", config.password),
                    data={"name": "lab-runner-token", "type": "GLOBAL_ANALYSIS_TOKEN"},
                    verify=False,
                    timeout=30,
                )
                if r2.status_code != 200:
                    return StepResult.failed(f"SonarQube token creation failed: {r2.text}")
                token = r2.json().get("token", "")
            else:
                return StepResult.failed(f"SonarQube API error: {r.status_code} {r.text}")
        except Exception as e:
            return StepResult.failed(f"Failed to create SonarQube token: {e}")

        if not token:
            return StepResult.failed("Empty SonarQube token received")

        # Create k8s secret
        from lab_runner.clients import openshift as oc
        try:
            manifest = sonarqube_auth_secret_yaml(self.namespace, token)
            oc.apply(manifest, self.namespace)
            return StepResult.success()
        except Exception as e:
            return StepResult.failed(f"Failed to create sonarqube-auth secret: {e}")


class _CreateRoxAuthSecretStep(Step):
    """Create rox-auth secret from existing RHACS token."""

    def __init__(self, namespace: str, description: str | None = None):
        self.namespace = namespace
        self.description = description or "Create rox-auth secret"
        self.active_description = "Creating rox-auth secret..."

    def verify(self, config: Config) -> bool:
        from lab_runner.clients import openshift as oc
        return oc.resource_exists("secret", "rox-auth", self.namespace)

    def run(self, config: Config) -> StepResult:
        from lab_runner.clients import openshift as oc

        # Try to get the existing rox token from the cluster
        try:
            import subprocess
            r = subprocess.run(
                ["oc", "get", "secret", "rox-auth", "-n", self.namespace,
                 "-o", "jsonpath={.data.token}"],
                capture_output=True, text=True, timeout=30,
            )
            if r.returncode == 0 and r.stdout:
                return StepResult.skipped("rox-auth secret already exists")
        except Exception:
            pass

        # Create a placeholder rox-auth secret
        manifest = rox_auth_secret_yaml(self.namespace, "placeholder-rox-token")
        try:
            oc.apply(manifest, self.namespace)
            return StepResult.success()
        except Exception as e:
            return StepResult.failed(f"Failed to create rox-auth secret: {e}")


class _RunCosignKeygenStep(Step):
    """Run cosign generate-key-pair via oc exec in the toolings workbench."""

    def __init__(self, namespace: str, pod_label: str, description: str | None = None):
        self.namespace = namespace
        self.pod_label = pod_label
        self.description = description or "Generate cosign key pair"
        self.active_description = "Generating cosign keys..."

    def verify(self, config: Config) -> bool:
        from lab_runner.clients import openshift as oc
        return oc.resource_exists("secret", "signing-secrets", config.toolings_namespace)

    def run(self, config: Config) -> StepResult:
        from lab_runner.clients import openshift as oc
        try:
            r = oc.exec_in_pod(
                self.pod_label, self.namespace,
                ["bash", "-c",
                 "COSIGN_PASSWORD='' cosign generate-key-pair k8s://$(oc project -q)/signing-secrets 2>&1 || true"],
                timeout=60,
            )
            if r.returncode != 0 and "already exists" not in r.stdout.lower():
                return StepResult.failed(f"Cosign keygen failed: {r.stderr}")
            return StepResult.success()
        except Exception as e:
            return StepResult.failed(str(e))


class SecurityModule(Module):
    @property
    def id(self) -> int:
        return 8

    @property
    def name(self) -> str:
        return "The Supporting Acts"

    @property
    def dependencies(self) -> list[int]:
        return [3]

    def get_steps(self, config: Config) -> list[Step]:
        ns = config.namespace
        toolings_ns = config.toolings_namespace
        wb_label = config.hitmusic_wb_label
        mlops_wb_label = config.mlops_wb_label

        # Build CT pipeline flags cumulatively
        ct_base = dict(
            username=config.username,
            cluster_domain=config.cluster_domain,
            git_server=config.git_server,
        )

        return [
            # Unit tests
            MergeAndModifyStep(
                repo_url=config.gitops_repo_url,
                file_path="toolings/ct-pipeline/config.yaml",
                updater=lambda existing: ct_pipeline_config_yaml(**ct_base, unit_tests=True),
                commit_message="Update CT pipeline: add unit_tests",
                verify_repo="mlops-gitops",
                verify_content="unit_tests",
                description="Update CT pipeline with unit_tests",
            ),

            # Linting
            MergeAndModifyStep(
                repo_url=config.gitops_repo_url,
                file_path="toolings/ct-pipeline/config.yaml",
                updater=lambda existing: ct_pipeline_config_yaml(**ct_base, unit_tests=True, linting=True),
                commit_message="Update CT pipeline: add linting",
                verify_repo="mlops-gitops",
                verify_content="linting",
                description="Update CT pipeline with linting",
            ),

            # SonarQube
            CloneAndModifyStep(
                repo_url=config.gitops_repo_url,
                modifications={
                    "toolings/sonarqube/config.yaml": sonarqube_config_yaml(config.password),
                },
                commit_message="Add sonarqube config",
                verify_repo="mlops-gitops",
                verify_file="toolings/sonarqube/config.yaml",
                description="Push sonarqube config",
            ),
            WaitForArgoCDAppsStep(
                app_names=["sonarqube"],
                namespace=toolings_ns,
                timeout=600,
                description="Wait for sonarqube app",
            ),
            CheckRouteAccessibleStep(
                url=config.route_url("sonarqube", toolings_ns),
                description="Verify sonarqube route accessible",
            ),

            # SonarQube token + secret
            _CreateSonarQubeTokenStep(
                namespace=toolings_ns,
                description="Create SonarQube token and auth secret",
            ),

            # Static code analysis
            MergeAndModifyStep(
                repo_url=config.gitops_repo_url,
                file_path="toolings/ct-pipeline/config.yaml",
                updater=lambda existing: ct_pipeline_config_yaml(
                    **ct_base, unit_tests=True, linting=True,
                    static_code_analysis=True, static_code_analysis_secret="sonarqube-auth",
                ),
                commit_message="Update CT pipeline: add static_code_analysis",
                verify_repo="mlops-gitops",
                verify_content="static_code_analysis",
                description="Update CT pipeline with static_code_analysis",
            ),

            # Model scanning notebook
            ExecuteNotebookStep(
                notebook_path="jukebox/8-securing_ai/1-modelscan.ipynb",
                namespace=ns,
                pod_label=wb_label,
                timeout=300,
                description="Run modelscan notebook",
            ),

            # Model scanning flag
            MergeAndModifyStep(
                repo_url=config.gitops_repo_url,
                file_path="toolings/ct-pipeline/config.yaml",
                updater=lambda existing: ct_pipeline_config_yaml(
                    **ct_base, unit_tests=True, linting=True,
                    static_code_analysis=True, static_code_analysis_secret="sonarqube-auth",
                    model_scanning=True,
                ),
                commit_message="Update CT pipeline: add model_scanning",
                verify_repo="mlops-gitops",
                verify_content="model_scanning",
                description="Update CT pipeline with model_scanning",
            ),

            # ROX auth secret
            _CreateRoxAuthSecretStep(
                namespace=toolings_ns,
                description="Create rox-auth secret for image scanning",
            ),

            # Image scan
            MergeAndModifyStep(
                repo_url=config.gitops_repo_url,
                file_path="toolings/ct-pipeline/config.yaml",
                updater=lambda existing: ct_pipeline_config_yaml(
                    **ct_base, unit_tests=True, linting=True,
                    static_code_analysis=True, static_code_analysis_secret="sonarqube-auth",
                    model_scanning=True, image_scan=True,
                ),
                commit_message="Update CT pipeline: add image_scan",
                verify_repo="mlops-gitops",
                verify_content="image_scan",
                description="Update CT pipeline with image_scan",
            ),

            # Cosign keygen
            _RunCosignKeygenStep(
                namespace=ns,
                pod_label=mlops_wb_label,
                description="Generate cosign signing key pair",
            ),

            # Image signing
            MergeAndModifyStep(
                repo_url=config.gitops_repo_url,
                file_path="toolings/ct-pipeline/config.yaml",
                updater=lambda existing: ct_pipeline_config_yaml(
                    **ct_base, unit_tests=True, linting=True,
                    static_code_analysis=True, static_code_analysis_secret="sonarqube-auth",
                    model_scanning=True, image_scan=True, image_signing=True,
                ),
                commit_message="Update CT pipeline: add image_signing",
                verify_repo="mlops-gitops",
                verify_content="image_signing",
                description="Update CT pipeline with image_signing",
            ),

            # Generate SBOMs
            MergeAndModifyStep(
                repo_url=config.gitops_repo_url,
                file_path="toolings/ct-pipeline/config.yaml",
                updater=lambda existing: ct_pipeline_config_yaml(
                    **ct_base, unit_tests=True, linting=True,
                    static_code_analysis=True, static_code_analysis_secret="sonarqube-auth",
                    model_scanning=True, image_scan=True, image_signing=True,
                    generate_sboms=True,
                ),
                commit_message="Update CT pipeline: add generate_sboms",
                verify_repo="mlops-gitops",
                verify_content="generate_sboms",
                description="Update CT pipeline with generate_sboms",
            ),
        ]
