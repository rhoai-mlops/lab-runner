"""Configuration dataclass with all derived URLs and namespaces."""

from dataclasses import dataclass


@dataclass
class Config:
    username: str
    password: str
    cluster_domain: str
    git_server: str = ""
    dry_run: bool = False
    verbose: bool = False

    def __post_init__(self):
        if not self.git_server:
            self.git_server = f"gitea-gitea.{self.cluster_domain}"

    # Derived properties
    @property
    def api_url(self) -> str:
        domain_parts = self.cluster_domain.split(".", 1)
        base = domain_parts[1] if len(domain_parts) > 1 else self.cluster_domain
        return f"https://api.{base}:6443"

    @property
    def namespace(self) -> str:
        return f"{self.username}-jukebox"

    @property
    def toolings_namespace(self) -> str:
        return f"{self.username}-toolings"

    @property
    def test_namespace(self) -> str:
        return f"{self.username}-test"

    @property
    def prod_namespace(self) -> str:
        return f"{self.username}-prod"

    @property
    def gitea_url(self) -> str:
        return f"https://gitea-gitea.{self.cluster_domain}"

    @property
    def gitea_api_url(self) -> str:
        return f"{self.gitea_url}/api/v1"

    @property
    def argocd_url(self) -> str:
        return f"https://argocd-server-{self.username}-toolings.{self.cluster_domain}"

    @property
    def minio_ui_url(self) -> str:
        return f"https://minio-ui-{self.namespace}.{self.cluster_domain}"

    @property
    def minio_api_url(self) -> str:
        return f"http://minio-service.{self.namespace}.svc.cluster.local:9000"

    # Git repos
    @property
    def jukebox_repo_url(self) -> str:
        return f"{self.gitea_url}/{self.username}/jukebox.git"

    @property
    def gitops_repo_url(self) -> str:
        return f"{self.gitea_url}/{self.username}/mlops-gitops.git"

    @property
    def helmcharts_repo_url(self) -> str:
        return f"{self.gitea_url}/{self.username}/mlops-helmcharts.git"

    @property
    def jukebox_ui_repo_url(self) -> str:
        return f"{self.gitea_url}/{self.username}/jukebox-ui.git"

    # Workbench pod labels
    @property
    def hitmusic_wb_label(self) -> str:
        return f"notebook-name={self.username}-hitmusic-wb"

    @property
    def mlops_wb_label(self) -> str:
        return f"notebook-name={self.username}-mlops-toolings"

    def route_url(self, name: str, ns: str | None = None) -> str:
        ns = ns or self.namespace
        return f"https://{name}-{ns}.{self.cluster_domain}"
