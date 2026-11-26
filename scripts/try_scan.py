import sys
from pathlib import Path

import yaml

from enterprise_search.connectors.local_folder import LocalFolderConnector
from enterprise_search.security.acl_policy import load_policy

dataset = sys.argv[1]
limit = int(sys.argv[2]) if len(sys.argv) > 2 else None
cfg = yaml.safe_load(Path("configs/sources.yaml").read_text())
src = cfg["sources"][dataset]

connector = LocalFolderConnector(
    dataset,
    Path(cfg["data_root"]) / src["path"],
    load_policy(),
    include_ext=src["include_ext"],
    max_files=limit,
)
refs = connector.scan()
print(f"{dataset}: {len(refs)} files, " f"{sum(ref.size_bytes for ref in refs) / 1e6:.1f} MB")
for ref in refs[:3]:
    print(" ", ref.doc_id, ref.version, connector.get_permissions(ref.doc_id))
