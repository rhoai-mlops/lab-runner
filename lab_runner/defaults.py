"""Default values, templates, and file contents for AI500 lab modules."""

# ── Helm chart paths (relative to mlops-helmcharts repo) ──────────────

CHART_MODEL_SIMPLE = "charts/model-deployment/simple"
CHART_MODEL_TRANSFORMER = "charts/model-deployment/music-transformer"
CHART_MODEL_TRANSFORMER_FEAST = "charts/model-deployment/music-transformer-with-feast"
CHART_PIPELINES = "charts/pipelines"
CHART_GRAFANA = "charts/grafana"
CHART_BOOTSTRAP = "charts/bootstrap"
CHART_MINIO = "charts/minio"
CHART_DSPA = "charts/dspa"
CHART_MODEL_REGISTRY = "charts/model-registry"
CHART_FEAST_DB = "charts/feast-database"
CHART_FEAST_UI = "charts/feast-ui"
CHART_ALERTING = "charts/alerting"
CHART_TRUSTYAI = "charts/trustyai"
CHART_DATABASE = "charts/database"
CHART_POST_DEPLOY = "charts/post-deployment-pipeline"
CHART_CT_PIPELINE = "charts/pipelines"
CHART_SONARQUBE = "charts/sonarqube"

# ── Workbench images ──────────────────────────────────────────────────

HITMUSIC_WB_IMAGE = "image-registry.openshift-image-registry.svc:5000/redhat-ods-applications/s2i-generic-data-science-notebook:2024.2"
MLOPS_WB_IMAGE = "image-registry.openshift-image-registry.svc:5000/redhat-ods-applications/ml500-code-server:0.5"

# ── Model serving manifests ──────────────────────────────────────────


def serving_runtime_yaml(namespace: str) -> str:
    return f"""---
apiVersion: serving.kserve.io/v1alpha1
kind: ServingRuntime
metadata:
  annotations:
    opendatahub.io/apiProtocol: REST
    opendatahub.io/template-display-name: OpenVINO Model Server
    opendatahub.io/template-name: ovms
  name: jukebox-ovms
  namespace: {namespace}
  labels:
    opendatahub.io/dashboard: 'true'
spec:
  builtInAdapter:
    modelLoadingTimeoutMillis: 90000
  containers:
    - args:
        - '--model_name={{{{.Name}}}}'
        - '--port=8001'
        - '--rest_port=8888'
        - '--model_path=/mnt/models'
        - '--target_device=CPU'
      image: 'quay.io/opendatahub/openvino_model_server:stable'
      name: kserve-container
      ports:
        - containerPort: 8888
          name: http1
          protocol: TCP
  multiModel: false
  supportedModelFormats:
    - autoSelect: true
      name: openvino_ir
"""


def inference_service_yaml(namespace: str, username: str) -> str:
    return f"""---
apiVersion: serving.kserve.io/v1beta1
kind: InferenceService
metadata:
  annotations:
    security.opendatahub.io/enable-auth: 'false'
    serving.kserve.io/deploymentMode: RawDeployment
  name: jukebox
  namespace: {namespace}
  labels:
    opendatahub.io/dashboard: 'true'
spec:
  predictor:
    maxReplicas: 1
    minReplicas: 1
    model:
      modelFormat:
        name: openvino_ir
      resources:
        limits:
          cpu: '2'
          memory: 4Gi
        requests:
          cpu: '1'
          memory: 2Gi
      runtime: jukebox-ovms
      storageUri: 's3://models/jukebox/'
"""


# ── ArgoCD ApplicationSet templates ──────────────────────────────────


def appset_toolings_yaml(username: str, cluster_domain: str) -> str:
    return f"""---
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: mlops-toolings-project
spec:
  clusterResourceWhitelist:
  - group: '*'
    kind: '*'
  destinations:
  - namespace: '*'
    server: '*'
  sourceRepos:
  - '*'
---
apiVersion: argoproj.io/v1alpha1
kind: ApplicationSet
metadata:
  name: mlops-toolings-appset
spec:
  goTemplate: true
  generators:
  - git:
      repoURL: "https://gitea-gitea.{cluster_domain}/{username}/mlops-gitops.git"
      revision: main
      files:
      - path: toolings/**/config.yaml
  template:
    metadata:
      name: "{{{{{{ .path.basename }}}}}}"
    spec:
      destination:
        server: https://kubernetes.default.svc
        namespace: {username}-toolings
      project: mlops-toolings-project
      sources:
        - ref: app-values
          repoURL: "https://gitea-gitea.{cluster_domain}/{username}/mlops-gitops.git"
          targetRevision: main
        - helm:
            valueFiles:
              - $app-values/toolings/{{{{{{ .path.basename }}}}}}/config.yaml
          path: '{{{{{{ .chart_path }}}}}}'
          repoURL: '{{{{{{ .repo_url | default "https://github.com/rhoai-mlops/mlops-helmcharts.git" }}}}}}'
          targetRevision: '{{{{{{ .target_revision | default "main" }}}}}}'
      syncPolicy:
        automated:
          prune: true
          selfHeal: true
        syncOptions:
          - Validate=true
"""


def appset_test_yaml(username: str, cluster_domain: str) -> str:
    return f"""---
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: jukebox-test-project
spec:
  clusterResourceWhitelist:
  - group: '*'
    kind: '*'
  destinations:
  - namespace: '*'
    server: '*'
  sourceRepos:
  - '*'
---
apiVersion: argoproj.io/v1alpha1
kind: ApplicationSet
metadata:
  name: jukebox-test-appset
spec:
  goTemplate: true
  generators:
  - git:
      repoURL: "https://gitea-gitea.{cluster_domain}/{username}/mlops-gitops.git"
      revision: main
      files:
      - path: model-deployments/test/**/config.yaml
  template:
    metadata:
      name: "{{{{{{ .path.basename }}}}}}-test"
    spec:
      destination:
        server: https://kubernetes.default.svc
        namespace: {username}-test
      project: jukebox-test-project
      sources:
        - ref: app-values
          repoURL: "https://gitea-gitea.{cluster_domain}/{username}/mlops-gitops.git"
          targetRevision: main
        - helm:
            valueFiles:
              - '$app-values/model-deployments/test/{{{{{{ .path.basename }}}}}}/config.yaml'
          path: '{{{{{{ .chart_path }}}}}}'
          repoURL: '{{{{{{ .repo_url | default "https://github.com/rhoai-mlops/mlops-helmcharts.git" }}}}}}'
          targetRevision: '{{{{{{ .target_revision | default "main" }}}}}}'
      syncPolicy:
        automated:
          prune: false
          selfHeal: true
        syncOptions:
          - Validate=true
"""


def appset_prod_yaml(username: str, cluster_domain: str) -> str:
    return f"""---
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: jukebox-prod-project
spec:
  clusterResourceWhitelist:
  - group: '*'
    kind: '*'
  destinations:
  - namespace: '*'
    server: '*'
  sourceRepos:
  - '*'
---
apiVersion: argoproj.io/v1alpha1
kind: ApplicationSet
metadata:
  name: jukebox-prod-appset
spec:
  goTemplate: true
  generators:
  - git:
      repoURL: "https://gitea-gitea.{cluster_domain}/{username}/mlops-gitops.git"
      revision: main
      files:
      - path: model-deployments/prod/**/config.yaml
  template:
    metadata:
      name: "{{{{{{ .path.basename }}}}}}-prod"
    spec:
      destination:
        server: https://kubernetes.default.svc
        namespace: {username}-prod
      project: jukebox-prod-project
      sources:
        - ref: app-values
          repoURL: "https://gitea-gitea.{cluster_domain}/{username}/mlops-gitops.git"
          targetRevision: main
        - helm:
            valueFiles:
              - '$app-values/model-deployments/prod/{{{{{{ .path.basename }}}}}}/config.yaml'
          path: '{{{{{{ .chart_path }}}}}}'
          repoURL: '{{{{{{ .repo_url | default "https://github.com/rhoai-mlops/mlops-helmcharts.git" }}}}}}'
          targetRevision: '{{{{{{ .target_revision | default "main" }}}}}}'
      syncPolicy:
        automated:
          prune: false
          selfHeal: true
        syncOptions:
          - Validate=true
"""


# ── GitOps config.yaml templates ─────────────────────────────────────


def bootstrap_config_yaml(username: str) -> str:
    return f"""chart_path: charts/bootstrap
bindings: &binds
  - name: {username}
    kind: User
    role: admin
namespaces:
  - name: {username}-test
    bindings: *binds
  - name: {username}-prod
    bindings: *binds
"""


def minio_config_yaml() -> str:
    return """---
chart_path: charts/minio
buckets:
  - name: pipeline
  - name: models
"""


def minio_with_data_config_yaml() -> str:
    return """---
chart_path: charts/minio
buckets:
  - name: pipeline
  - name: models
  - name: data
  - name: data-cache
"""


def model_registry_config_yaml() -> str:
    return """---
chart_path: charts/model-registry
"""


def dspa_config_yaml() -> str:
    return """---
chart_path: charts/dspa
"""


def model_test_config_yaml() -> str:
    return """---
chart_path: charts/model-deployment/simple
"""


def model_prod_config_yaml() -> str:
    return """---
chart_path: charts/model-deployment/simple
"""


def jukebox_ui_test_config_yaml(username: str, cluster_domain: str) -> str:
    return f"""---
repo_url: https://github.com/rhoai-mlops/jukebox-ui.git
chart_path: chart
MODEL_ENDPOINT: "https://jukebox-{username}-test.{cluster_domain}"
image:
  tag: "simple-0.2"
"""


def jukebox_ui_prod_config_yaml(username: str, cluster_domain: str) -> str:
    return f"""---
repo_url: https://github.com/rhoai-mlops/jukebox-ui.git
chart_path: chart
MODEL_ENDPOINT: "https://jukebox-{username}-prod.{cluster_domain}"
image:
  tag: "simple-0.2"
"""


def ct_pipeline_config_yaml(
    username: str,
    cluster_domain: str,
    git_server: str = "",
    alert_trigger: bool = False,
    unit_tests: bool = False,
    linting: bool = False,
    static_code_analysis: bool = False,
    static_code_analysis_secret: str = "",
    model_scanning: bool = False,
    image_scan: bool = False,
    image_signing: bool = False,
    generate_sboms: bool = False,
    apply_feature_changes: bool = False,
) -> str:
    gs = git_server or f"gitea-gitea.{cluster_domain}"
    yaml_str = f"""---
chart_path: charts/pipelines
USER_NAME: {username}
CLUSTER_DOMAIN: {cluster_domain}
GIT_SERVER: {gs}
"""
    if alert_trigger:
        yaml_str += "alert_trigger: true\n"
    if unit_tests:
        yaml_str += "unit_tests: true\n"
    if linting:
        yaml_str += "linting: true\n"
    if static_code_analysis:
        yaml_str += "static_code_analysis: true\n"
        if static_code_analysis_secret:
            yaml_str += f"static_code_analysis_secret: {static_code_analysis_secret}\n"
    if model_scanning:
        yaml_str += "model_scanning: true\n"
    if image_scan:
        yaml_str += "image_scan: true\n"
    if image_signing:
        yaml_str += "image_signing: true\n"
    if generate_sboms:
        yaml_str += "generate_sboms: true\n"
    if apply_feature_changes:
        yaml_str += "apply_feature_changes: true\n"
    return yaml_str


def post_deployment_config_yaml() -> str:
    return """---
chart_path: charts/post-deployment-pipeline
"""


def grafana_config_yaml(include_trusty: bool = False) -> str:
    yaml_str = """---
chart_path: charts/grafana
operator: false
ignoreHelmHooks: true
"""
    if include_trusty:
        yaml_str += "trustyai: true\n"
    return yaml_str


def trustyai_config_yaml() -> str:
    return """---
chart_path: charts/trustyai
"""


def alerting_config_yaml(username: str, cluster_domain: str) -> str:
    return f"""---
chart_path: charts/alerting
USER_NAME: {username}
CLUSTER_DOMAIN: {cluster_domain}
"""


def feast_database_config_yaml(username: str, git_server: str) -> str:
    return f"""---
chart_path: charts/feast-database
USER_NAME: {username}
GIT_SERVER: {git_server}
"""


def feast_server_config_yaml() -> str:
    return """---
chart_path: charts/feast-server
"""


def feast_ui_config_yaml() -> str:
    return """---
chart_path: charts/feast-ui
"""


def sonarqube_config_yaml(password: str) -> str:
    return f"""---
chart_path: charts/sonarqube
adminPassword: {password}
"""


def database_config_yaml() -> str:
    return """---
chart_path: charts/database
"""


# ── Model deployment config variants ─────────────────────────────────


def model_transformer_test_config_yaml() -> str:
    return """---
chart_path: charts/model-deployment/music-transformer
"""


def model_transformer_prod_config_yaml() -> str:
    return """---
chart_path: charts/model-deployment/music-transformer
"""


def model_transformer_autoscale_config_yaml() -> str:
    return """---
chart_path: charts/model-deployment/music-transformer
autoscaling: true
"""


def model_transformer_canary_config_yaml() -> str:
    return """---
chart_path: charts/model-deployment/music-transformer
autoscaling: true
canary:
  trafficPercent: 20
"""


def model_transformer_feast_test_config_yaml() -> str:
    return """---
chart_path: charts/model-deployment/music-transformer-with-feast
"""


def jukebox_ui_transformer_test_config_yaml(username: str, cluster_domain: str) -> str:
    return f"""---
repo_url: https://github.com/rhoai-mlops/jukebox-ui.git
chart_path: chart
MODEL_ENDPOINT: "https://jukebox-{username}-test.{cluster_domain}"
image:
  tag: "transformer-0.2"
"""


def jukebox_ui_transformer_prod_config_yaml(username: str, cluster_domain: str) -> str:
    return f"""---
repo_url: https://github.com/rhoai-mlops/jukebox-ui.git
chart_path: chart
MODEL_ENDPOINT: "https://jukebox-{username}-prod.{cluster_domain}"
image:
  tag: "transformer-0.2"
"""


def jukebox_ui_feast_test_config_yaml(username: str, cluster_domain: str) -> str:
    return f"""---
repo_url: https://github.com/rhoai-mlops/jukebox-ui.git
chart_path: chart
MODEL_ENDPOINT: "https://jukebox-{username}-test.{cluster_domain}"
image:
  tag: "feast-0.2"
"""


# ── Secret manifests ─────────────────────────────────────────────────


def sonarqube_auth_secret_yaml(namespace: str, token: str) -> str:
    import base64
    b64_token = base64.b64encode(token.encode()).decode()
    return f"""---
apiVersion: v1
kind: Secret
metadata:
  name: sonarqube-auth
  namespace: {namespace}
type: Opaque
data:
  token: {b64_token}
"""


def rox_auth_secret_yaml(namespace: str, token: str) -> str:
    import base64
    b64_token = base64.b64encode(token.encode()).decode()
    return f"""---
apiVersion: v1
kind: Secret
metadata:
  name: rox-auth
  namespace: {namespace}
type: Opaque
data:
  token: {b64_token}
"""
