"""Notebook execution steps: run Jupyter notebooks inside workbench pods."""

import json

from lab_runner.clients import openshift as oc
from lab_runner.config import Config
from lab_runner.steps.base import Step, StepResult


class ExecuteNotebookStep(Step):
    """Execute a Jupyter notebook inside a workbench pod via oc exec.

    Optionally performs placeholder replacements in notebook cells before execution.
    """

    def __init__(
        self,
        notebook_path: str,
        namespace: str,
        pod_label: str,
        replacements: dict[str, str] | None = None,
        timeout: int = 600,
        description: str | None = None,
    ):
        self.notebook_path = notebook_path
        self.namespace = namespace
        self.pod_label = pod_label
        self.replacements = replacements or {}
        self.timeout = timeout
        nb_name = notebook_path.rsplit("/", 1)[-1]
        self.description = description or f"Execute notebook: {nb_name}"
        self.active_description = f"Running {nb_name}..."

    def verify(self, config: Config) -> bool:
        # Always re-run notebooks by default
        return False

    def skip_if_done(self) -> bool:
        return False

    def run(self, config: Config) -> StepResult:
        full_path = f"/opt/app-root/src/{self.notebook_path}"

        try:
            # If replacements needed, read the notebook, apply substitutions, write back
            if self.replacements:
                r = oc.exec_in_pod(
                    self.pod_label, self.namespace,
                    ["cat", full_path],
                    timeout=30,
                )
                if r.returncode != 0:
                    return StepResult.failed(f"Cannot read notebook: {r.stderr}")

                try:
                    nb_content = json.loads(r.stdout)
                except json.JSONDecodeError:
                    return StepResult.failed("Notebook is not valid JSON")

                # Apply replacements in all code cells
                for cell in nb_content.get("cells", []):
                    if cell.get("cell_type") != "code":
                        continue
                    source = cell.get("source", [])
                    new_source = []
                    for line in source:
                        for placeholder, value in self.replacements.items():
                            line = line.replace(placeholder, value)
                        new_source.append(line)
                    cell["source"] = new_source

                # Write modified notebook back
                nb_json = json.dumps(nb_content)
                w = oc.exec_in_pod(
                    self.pod_label, self.namespace,
                    ["bash", "-c", f"cat > {full_path}"],
                    timeout=30,
                )
                # Use a different approach: write via python in the pod
                escape_json = nb_json.replace("'", "'\\''")
                w = oc.exec_in_pod(
                    self.pod_label, self.namespace,
                    ["python", "-c",
                     f"import json; f=open('{full_path}','w'); "
                     f"json.dump(json.loads(open('{full_path}').read()), f); f.close()"],
                    timeout=30,
                )
                # Actually, write via base64 to avoid shell quoting issues
                import base64
                b64 = base64.b64encode(nb_json.encode()).decode()
                w = oc.exec_in_pod(
                    self.pod_label, self.namespace,
                    ["bash", "-c",
                     f"echo '{b64}' | base64 -d > {full_path}"],
                    timeout=30,
                )
                if w.returncode != 0:
                    return StepResult.failed(f"Failed to write modified notebook: {w.stderr}")

            # Execute the notebook using jupyter nbconvert
            r = oc.exec_in_pod(
                self.pod_label, self.namespace,
                ["jupyter", "nbconvert", "--to", "notebook", "--execute",
                 full_path,
                 f"--ExecutePreprocessor.timeout={self.timeout}",
                 "--output", full_path.rsplit("/", 1)[-1]],
                timeout=self.timeout + 60,
            )

            if r.returncode != 0:
                error_output = (r.stderr or r.stdout or "").strip()
                return StepResult.failed(
                    f"Notebook execution failed: {full_path}",
                    output=error_output,
                )
            return StepResult.success(output=r.stdout)

        except Exception as e:
            return StepResult.failed(str(e))


class PatchWorkbenchResourcesStep(Step):
    """Patch a Notebook CR to change CPU/memory and wait for pod restart."""

    def __init__(
        self,
        notebook_name: str,
        namespace: str,
        cpu: str,
        memory: str,
        description: str | None = None,
    ):
        self.notebook_name = notebook_name
        self.namespace = namespace
        self.cpu = cpu
        self.memory = memory
        self.description = description or f"Patch workbench '{notebook_name}' resources to {cpu} CPU, {memory} memory"
        self.active_description = f"Patching {notebook_name} resources..."

    def verify(self, config: Config) -> bool:
        data = oc.get_json("notebook", self.notebook_name, self.namespace)
        if data is None:
            return False
        containers = (data.get("spec", {}).get("template", {})
                      .get("spec", {}).get("containers", []))
        if not containers:
            return False
        requests = containers[0].get("resources", {}).get("requests", {})
        return requests.get("cpu") == self.cpu and requests.get("memory") == self.memory

    def run(self, config: Config) -> StepResult:
        import time

        patch = json.dumps({
            "spec": {
                "template": {
                    "spec": {
                        "containers": [{
                            "name": self.notebook_name,
                            "resources": {
                                "requests": {"cpu": self.cpu, "memory": self.memory},
                                "limits": {"cpu": self.cpu, "memory": self.memory},
                            }
                        }]
                    }
                }
            }
        })

        try:
            import subprocess
            r = subprocess.run(
                ["oc", "patch", f"notebook/{self.notebook_name}",
                 "-n", self.namespace,
                 "--type=merge", f"-p={patch}"],
                capture_output=True, text=True, timeout=60,
            )
            if r.returncode != 0:
                return StepResult.failed(f"Patch failed: {r.stderr}")

            # Wait for pod to restart with new resources
            label = f"notebook-name={self.notebook_name}"
            deadline = time.time() + 300
            time.sleep(15)  # Give time for rollout to start
            while time.time() < deadline:
                if oc.pod_is_running(label, self.namespace):
                    return StepResult.success()
                time.sleep(10)
            return StepResult.failed("Timed out waiting for workbench restart")

        except Exception as e:
            return StepResult.failed(str(e))
