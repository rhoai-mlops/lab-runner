from lab_runner.modules.m01_inner_loop import InnerLoopModule
from lab_runner.modules.m02_pipelines import PipelinesModule
from lab_runner.modules.m03_mlops import MLOpsModule
from lab_runner.modules.m04_monitoring import MonitoringModule
from lab_runner.modules.m05_data_versioning import DataVersioningModule
from lab_runner.modules.m06_adv_deployments import AdvancedDeploymentsModule
from lab_runner.modules.m07_feature_store import FeatureStoreModule
from lab_runner.modules.m08_security import SecurityModule

MODULE_REGISTRY: dict[int, type] = {
    1: InnerLoopModule,
    2: PipelinesModule,
    3: MLOpsModule,
    4: MonitoringModule,
    5: DataVersioningModule,
    6: AdvancedDeploymentsModule,
    7: FeatureStoreModule,
    8: SecurityModule,
}
