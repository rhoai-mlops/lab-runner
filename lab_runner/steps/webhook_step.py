"""Gitea webhook creation step."""

from lab_runner.clients.gitea import GiteaClient
from lab_runner.config import Config
from lab_runner.steps.base import Step, StepResult


class CreateGiteaWebhookStep(Step):
    """Create a webhook on a Gitea repository."""

    def __init__(
        self,
        repo_name: str,
        target_url: str,
        events: list[str] | None = None,
        description: str | None = None,
    ):
        self.repo_name = repo_name
        self.target_url = target_url
        self.events = events or ["push"]
        self.description = description or f"Create webhook on '{repo_name}'"
        self.active_description = f"Creating webhook on {repo_name}..."

    def verify(self, config: Config) -> bool:
        client = GiteaClient(config.gitea_url, config.username, config.password)
        return client.webhook_exists(config.username, self.repo_name, self.target_url)

    def run(self, config: Config) -> StepResult:
        client = GiteaClient(config.gitea_url, config.username, config.password)
        try:
            if client.webhook_exists(config.username, self.repo_name, self.target_url):
                return StepResult.skipped("Webhook already exists")
            result = client.create_webhook(
                config.username,
                self.repo_name,
                self.target_url,
                events=self.events,
            )
            return StepResult.success(output=str(result))
        except Exception as e:
            return StepResult.failed(str(e))
