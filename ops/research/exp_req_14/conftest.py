"""exp_req_14 conftest: the acceptance suite runs only against a
workspace (PYTHONPATH=<workspace> or EXP_REQ_14_ACCEPTANCE_WS set).
Without a workspace it is excluded from collection, not failed.
The meta-test exercises it explicitly with PYTHONPATH set.
"""

import os

if not os.environ.get("PYTHONPATH", "").strip():
    collect_ignore = ["acceptance"]
else:
    collect_ignore = []
