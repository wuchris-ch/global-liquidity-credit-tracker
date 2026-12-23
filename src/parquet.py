"""One way to read Parquet files."""

from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq


def read_frame(path: str | Path) -> pd.DataFrame:
    """Read a local file without handing Arrow a Python file object.

    pd.read_parquet does, and Arrow can then abort the process as it exits
    (apache/arrow#54536), which failed scheduled updates at random.
    """
    return pq.read_table(str(path)).to_pandas()
